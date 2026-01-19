import os
import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="Superstore Dashboard", layout="wide")

# -----------------------------
# LOAD + CLEAN DATA
# -----------------------------
@st.cache_data
def load_data():
    path = os.path.join("data", "Superstore_Enriched.xlsx")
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
    for col in ["sales", "profit", "days_to_ship"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Recalculate profit margin in Python (reliable)
    df["profit_margin"] = (df["profit"] / df["sales"]).where(df["sales"] != 0)

    return df

df = load_data()

# -----------------------------
# PAGE TITLE
# -----------------------------
st.title("Superstore Sales & Operations Dashboard")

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
# TRANSFORMATIONS
# -----------------------------
region_summary = (
    filtered.groupby("region", as_index=False)
    .agg(
        total_sales=("sales", "sum"),
        total_profit=("profit", "sum"),
        avg_profit_margin=("profit_margin", "mean"),
        avg_days_to_ship=("days_to_ship", "mean"),
        pct_above_target=("above_target", lambda x: (x == "Yes").mean() if x.notna().any() else 0),
    )
)

# Profit margin as percent for chart/table
region_summary["avg_profit_margin_pct"] = (region_summary["avg_profit_margin"] * 100).fillna(0)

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
    "avg_profit_margin_pct": "Avg Profit Margin (%)",
    "avg_days_to_ship": "Avg Days to Ship",
    "pct_above_target": "% Above Target"
})[["Region", "Total Sales", "Total Profit", "Avg Profit Margin (%)", "Avg Days to Ship", "% Above Target"]]

st.dataframe(
    display_kpis.style.format({
        "Total Sales": "${:,.0f}",
        "Total Profit": "${:,.0f}",
        "Avg Profit Margin (%)": "{:.2f}",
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
        y="avg_profit_margin_pct",
        title="Average Profit Margin by Region (%)",
        labels={"region": "Region", "avg_profit_margin_pct": "Profit Margin (%)"},
        text="avg_profit_margin_pct"
    )

    fig_margin.update_traces(
        texttemplate="%{text:.1f}%",
        textposition="outside"
    )

    fig_margin.update_yaxes(
        zeroline=True,
        zerolinewidth=2,
        zerolinecolor="black"
    )

    st.plotly_chart(fig_margin, use_container_width=True)

fig_ship = px.pie(
    ship_summary,
    names="ship_performance",
    values="order_count",
    title="Shipping Performance Distribution"
)
st.plotly_chart(fig_ship, use_container_width=True)

st.caption("Built with pandas + Streamlit. Filters update KPIs and visuals.")



