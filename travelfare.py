"""TravelPulse Simple - 100% Python Travel Price Index App with Web Scraping."""

from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from bs4 import BeautifulSoup

# 1. Page Setup (Pure Python - no HTML or CSS needed!)
st.set_page_config(page_title="TravelPulse India (Simple)", page_icon="🚆", layout="wide")
st.title("TravelPulse India — Beginner App with Web Scraping")
st.caption("100% Python | Automated Web Scraping (BeautifulSoup) + Travel Price Index")


# 2. Helper: Check robots.txt before scraping any external website
def can_scrape(url):
    try:
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        rp = RobotFileParser()
        rp.set_url(robots_url)
        rp.read()
        return rp.can_fetch("TravelPulseBot", url)
    except Exception:
        return False


# 3. Helper: Parse HTML fare cards using BeautifulSoup
def scrape_html_fares(html_text, data_label):
    soup = BeautifulSoup(html_text, "html.parser")
    rows = []
    for card in soup.select(".fare-card"):
        rows.append(
            {
                "route": card.get("data-route", "").strip(),
                "mode": card.get("data-mode", "").strip(),
                "operator": card.get("data-operator", "").strip(),
                "platform": card.get("data-platform", "WebScraper").strip(),
                "travel_date": card.get("data-date", "").strip(),
                "departure_time": card.get("data-dep", "09:00").strip(),
                "duration_hrs": float(card.get("data-dur", 2.0)),
                "fare_inr": float(card.get("data-fare", 0)),
                "data_type": data_label,
            }
        )
    return pd.DataFrame(rows)


# 4. Load & Clean Data (CSV history + newly scraped rows)
def load_data():
    df = pd.read_csv("sample_fares.csv")
    if "scraped_df" in st.session_state and not st.session_state["scraped_df"].empty:
        df = pd.concat([df, st.session_state["scraped_df"]], ignore_index=True)

    df["travel_date"] = pd.to_datetime(df["travel_date"]).dt.strftime("%Y-%m-%d")
    df = df.dropna(subset=["route", "mode", "fare_inr"])
    df = df[df["fare_inr"] > 0]
    df = df.drop_duplicates()
    return df


# 5. Sidebar: Automated Web Scraper Controls
st.sidebar.header("1. Automated Web Scraper")
scrape_source = st.sidebar.radio(
    "Scraping Source",
    ["Built-in Demo HTML Page", "Permitted Public URL"],
)

custom_url = ""
if scrape_source == "Permitted Public URL":
    custom_url = st.sidebar.text_input("Enter permitted HTML URL", placeholder="https://...")

if st.sidebar.button("Run Web Scraper Now", type="primary"):
    if scrape_source == "Built-in Demo HTML Page":
        html_path = Path("sample_portal.html")
        if html_path.exists():
            scraped = scrape_html_fares(
                html_path.read_text(encoding="utf-8"),
                data_label="DEMO (Scraped HTML)",
            )
            st.session_state["scraped_df"] = scraped
            st.sidebar.success(f"Scraped {len(scraped)} fares from sample_portal.html!")
        else:
            st.sidebar.error("sample_portal.html not found.")
    else:
        if not custom_url:
            st.sidebar.warning("Please enter a valid URL.")
        elif not can_scrape(custom_url):
            st.sidebar.error("Blocked by robots.txt or invalid URL. Respecting site rules!")
        else:
            try:
                response = requests.get(custom_url, timeout=10)
                response.raise_for_status()
                scraped = scrape_html_fares(response.text, data_label="LIVE SCRAPED")
                if scraped.empty:
                    st.sidebar.warning("Connected, but no '.fare-card' elements found on that page.")
                else:
                    st.session_state["scraped_df"] = scraped
                    st.sidebar.success(f"Scraped {len(scraped)} live fares!")
            except Exception as err:
                st.sidebar.error(f"Scraping failed: {err}")

df = load_data()

# 6. Sidebar Filters
st.sidebar.divider()
st.sidebar.header("2. Filter Travel Options")

routes = ["All"] + sorted(df["route"].unique().tolist())
selected_route = st.sidebar.selectbox("Select Route", routes)

selected_mode = st.sidebar.radio("Transport Mode", ["All", "Flight", "Bus"])

max_fare_limit = int(df["fare_inr"].max())
budget = st.sidebar.slider("Maximum Budget (₹)", 500, max_fare_limit, max_fare_limit, step=100)

# Apply filters
filtered = df.copy()
if selected_route != "All":
    filtered = filtered[filtered["route"] == selected_route]
if selected_mode != "All":
    filtered = filtered[filtered["mode"] == selected_mode]
filtered = filtered[filtered["fare_inr"] <= budget]

if filtered.empty:
    st.warning("No matching options found. Try increasing your budget or changing filters.")
    st.stop()

# 7. Calculate Travel Price Index: (Current Avg / Base Avg) * 100
dates_sorted = sorted(filtered["travel_date"].unique())
base_date = dates_sorted[0]
latest_date = dates_sorted[-1]

base_avg = filtered[filtered["travel_date"] == base_date]["fare_inr"].mean()
latest_avg = filtered[filtered["travel_date"] == latest_date]["fare_inr"].mean()
price_index = (latest_avg / base_avg) * 100 if base_avg > 0 else 100.0
pct_change = price_index - 100.0

# 8. Top KPI Cards
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Options", len(filtered))
col2.metric("Average Fare", f"₹{filtered['fare_inr'].mean():,.0f}")
col3.metric("Cheapest Fare", f"₹{filtered['fare_inr'].min():,.0f}")
col4.metric("Travel Price Index (Base=100)", f"{price_index:.1f}", f"{pct_change:+.1f}%")

# 9. Highlight the Cheapest Option
cheapest = filtered.loc[filtered["fare_inr"].idxmin()]
st.success(
    f"Cheapest Option: **{cheapest['operator']}** ({cheapest['mode']}) on **{cheapest['platform']}** "
    f"for **₹{cheapest['fare_inr']:,.0f}** | Route: {cheapest['route']} on {cheapest['travel_date']} "
    f"[{cheapest['data_type']}]"
)

# 10. Interactive Charts (Plotly)
left_chart, right_chart = st.columns(2)

with left_chart:
    trend_df = filtered.groupby(["travel_date", "mode"], as_index=False)["fare_inr"].mean()
    fig_trend = px.line(
        trend_df,
        x="travel_date",
        y="fare_inr",
        color="mode",
        markers=True,
        title="Fare Trend Over Time (Flight vs Bus)",
        labels={"travel_date": "Date", "fare_inr": "Average Fare (₹)", "mode": "Mode"},
    )
    st.plotly_chart(fig_trend, use_container_width=True)

with right_chart:
    route_df = filtered.groupby(["route", "mode"], as_index=False)["fare_inr"].mean()
    fig_route = px.bar(
        route_df,
        x="route",
        y="fare_inr",
        color="mode",
        barmode="group",
        title="Average Fare by Route",
        labels={"route": "Route", "fare_inr": "Average Fare (₹)", "mode": "Mode"},
    )
    st.plotly_chart(fig_route, use_container_width=True)

# Travel Price Index Over Time Chart
index_over_time = filtered.groupby("travel_date", as_index=False)["fare_inr"].mean()
index_over_time["travel_price_index"] = (index_over_time["fare_inr"] / base_avg) * 100
fig_index = px.line(
    index_over_time,
    x="travel_date",
    y="travel_price_index",
    markers=True,
    title=f"Travel Price Index Over Time (Base Date: {base_date} = 100)",
    labels={"travel_date": "Date", "travel_price_index": "Price Index"},
)
fig_index.add_hline(y=100, line_dash="dash", annotation_text="Base = 100")
st.plotly_chart(fig_index, use_container_width=True)

# 11. Comparison Table + CSV Download
st.subheader("Compare All Options")
st.dataframe(filtered.sort_values("fare_inr"), use_container_width=True, hide_index=True)

st.download_button(
    "Download Filtered Fares (CSV)",
    data=filtered.to_csv(index=False).encode("utf-8"),
    file_name="filtered_fares.csv",
    mime="text/csv",
)
