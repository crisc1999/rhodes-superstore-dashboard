import os
import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="Superstore Dashboard", layout="wide")

DATA_PATH = os.path.join("data", "Superstore_Enriched.xlsx")

# -----------------------------
# LOAD + CLEAN DATA
# -----------------------------
@st.cache_data
def load_data(path: str) -> pd.DataFrame:
    df = pd.read_excel(path)

    # Standardize column names
    df.columns = (
        df.columns.astype(str)
        .str.strip()
        .str.lower()
        .str.replace(" ", "_")
    )

    # Parse dates safely
    if "order_date" in df.columns:
        df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
    if "ship_date" in df.columns:
        df["ship_date"] = pd.to_datetime(df["ship_date"], errors="coerce")

    # Force key numeric fields
    for col in ["sales", "profit", "days_to_ship", "target_profit_margin"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Profit margin (row-level) - avoid divide by zero
    df["profit_margin"] = (df["profit"] / df["sales"]).where(df["sales"] != 0)

    # Recompute above_target in Python for consistency
    if "target_profit_margin" in df.columns:
        df["above_target"] = df["profit_margin"] >= df["target_profit_margin"]
    else:
        # fallback if column not present
        df["above_target"] = pd.NA

    return df


# -----------------------------
# PAGE TITLE
# -----------------------------
st.title("Superstore Sales & Operations Dashboard")
st.caption("Built with pandas + Streamlit. Filters update KPIs and visuals.")

# Load
if not os.path.exists(DATA_PATH):
    st.error(f"Missing data file: {DATA_PATH}")
    st.stop()

df = load_data(DATA_PATH)

# -----------------------------
# FILTERS
# -----------------------------
st.sidebar.header("Filters")

# Region filter
regions = sorted(df["region"].dropna().unique().tolist()) if "region" in df.columns else []
selected_regions = st.sidebar.multiselect("Region", regions, default=regions)

# Date filter
if "order_date" not in df.columns or df["order_date"].isna().all():
    st.error("Order Date could not be parsed. Check the 'Order Date' column in your Excel file.")
    st.stop()

min_date = df["order_date"].min().date()
max_date = df["order_date"].max().date()

date_range = st.sidebar.date_input("Order Date Range", value=(min_date, max_date))

# Handle single-date selection
if isinstance(date_range, tuple) and len(date_range) == 2:
    start_date = pd.to_datetime(date_range[0])
    end_date = pd.to_datetime(date_range[1])
else:
    start_date = pd.to_datetime(date_range)
    end_date = pd.to_datetime(date_range)

# Apply filters
filtered = df.copy()

if selected_regions:
    filtered = filtered[filtered["region"].isin(selected_regions)]

filtered = filtered[
    (filtered["order_date"] >= start_date) &
    (filtered["order_date"] <= end_date)
]

# -----------------------------
# TOP KPIs (polish)
# -----------------------------
total_sales = filtered["sales"].sum(skipna=True)
total_profit = filtered["profit"].sum(skipna=True)
orders = len(filtered)

overall_margin = (total_profit / total_sales) if total_sales else 0

k1, k2, k3, k4 = st.columns(4)
k1.metric("Orders", f"{orders:,}")
k2.metric("Total Sales", f"${total_sales:,.0f}")
k3.metric("Total Profit", f"${total_profit:,.0f}")
k4.metric("Profit Margin", f"{overall_margin*100:.2f}%")

st.divider()

# -----------------------------
# TRANSFORMATIONS (correct + interview-ready)
# -----------------------------
region_summary = (
    filtered.groupby("region", as_index=False)
    .agg(
        total_sales=("sales", "sum"),
        total_profit=("profit", "sum"),
        avg_days_to_ship=("days_to_ship", "mean"),
        pct_above_target=("above_target", "mean"),
    )
)

# Weighted profit margin (best practice)
region_summary["profit_margin_pct"] = (
    (region_summary["total_profit"] / region_summary["total_sales"])
    .where(region_summary["total_sales"] != 0) * 100
).fillna(0)

# Replace NaN pct_above_target with 0 if missing
region_summary["pct_above_target"] = region_summary["pct_above_target"].fillna(0)

# Shipping performance distribution
if "ship_performance" in filtered.columns:
    ship_summary = (
        filtered.groupby("ship_performance", as_index=False)
        .size()
        .rename(columns={"size": "order_count"})
    )
else:
    ship_summary = pd.DataFrame({"ship_performance": [], "order_count": []})

# -----------------------------
# KPI TABLE (FORMATTED)
# -----------------------------
st.subheader("Region KPIs")

display_kpis = region_summary.rename(columns={
    "region": "Region",
    "total_sales": "Total Sales",
    "total_profit": "Total Profit",
    "profit_margin_pct": "Profit Margin (%)",
    "avg_days_to_ship": "Avg Days to Ship",
    "pct_above_target": "% Above Target"
})[["Region", "Total Sales", "Total Profit", "Profit Margin (%)", "Avg Days to Ship", "% Above Target"]]

st.dataframe(
    display_kpis.style.format({
        "Total Sales": "${:,.0f}",
        "Total Profit": "${:,.0f}",
        "Profit Margin (%)": "{:.2f}",
        "Avg Days to Ship": "{:.2f}",
        "% Above Target": "{:.0%}"
    }),
    use_container_width=True
)

# -----------------------------
# VISUALIZATIONS
# -----------------------------
col1, col2 = st.columns(2)

with col1:
    fig_sales = px.bar(
        region_summary,
        x="region",
        y="total_sales",
        title="Total Sales by Region",
        labels={"region": "Region", "total_sales": "Total Sales"}
    )
    st.plotly_chart(fig_sales, use_container_width=True)

with col2:
    fig_margin = px.bar(
        region_summary,
        x="region",
        y="profit_margin_pct",
        title="Profit Margin by Region (%)",
        labels={"region": "Region", "profit_margin_pct": "Profit Margin (%)"},
        text="profit_margin_pct"
    )

    fig_margin.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
    fig_margin.update_yaxes(zeroline=True, zerolinewidth=2, zerolinecolor="black")

    st.plotly_chart(fig_margin, use_container_width=True)

fig_ship = px.pie(
    ship_summary,
    names="ship_performance",
    values="order_count",
    title="Shipping Performance Distribution"
)
st.plotly_chart(fig_ship, use_container_width=True)

with st.expander("Download filtered data"):
    csv = filtered.to_csv(index=False).encode("utf-8")
    st.download_button("Download CSV", csv, file_name="superstore_filtered.csv", mime="text/csv")
