import os
from datetime import datetime
from typing import List, Dict, Any

import pandas as pd
import plotly.express as px
import pydeck as pdk
import streamlit as st

from microburbs_api import MicroburbsClient, load_sample_data, get_token_from_env


st.set_page_config(page_title="Microburbs Property Explorer (Sandbox)", page_icon="🏠", layout="wide")


@st.cache_data(show_spinner=False)
def fetch_properties_cached(token: str, suburb: str, state: str, postcode: str) -> List[Dict[str, Any]]:
    client = MicroburbsClient(token=token)
    return client.get_properties(
        suburb=suburb.strip() or None,
        state=state.strip() or None,
        postcode=postcode.strip() or None,
        limit=200,
    )


def to_dataframe(records: List[Dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame.from_records(records)
    # Ensure expected columns exist
    for col in [
        "id",
        "address",
        "suburb",
        "state",
        "postcode",
        "price",
        "bedrooms",
        "bathrooms",
        "car_spaces",
        "property_type",
        "latitude",
        "longitude",
        "listing_date",
        "agency",
        "url",
    ]:
        if col not in df.columns:
            df[col] = None

    # Best-effort type casting
    for numeric in ["price", "bedrooms", "bathrooms", "car_spaces", "latitude", "longitude"]:
        if numeric in df:
            df[numeric] = pd.to_numeric(df[numeric], errors="coerce")

    if "listing_date" in df:
        df["listing_date"] = pd.to_datetime(df["listing_date"], errors="coerce")

    return df


def main():
    st.title("🏠 Microburbs Sandbox: For Sale Properties Explorer")
    st.caption(
        "Explore properties for sale by suburb using the Microburbs Sandbox API. "
        "Filter results, view KPIs, analyze charts, and see listings on a map."
    )

    with st.sidebar:
        st.subheader("Settings")
        token_default = get_token_from_env("test")
        token = st.text_input("API Token (sandbox is 'test')", value=token_default, type="password")
        use_sample = st.toggle("Use sample data (skip API)", value=False)

        st.divider()
        st.subheader("Search")
        suburb = st.text_input("Suburb", value="", placeholder="e.g., Bondi")
        state = st.text_input("State", value="", placeholder="e.g., NSW")
        postcode = st.text_input("Postcode", value="", placeholder="e.g., 2026")

    # Data acquisition
    records: List[Dict[str, Any]] = []
    error_message = None
    missing_query = not (suburb.strip() or state.strip() or postcode.strip())
    if use_sample or missing_query:
        if missing_query and not use_sample:
            st.info("Enter at least one of suburb, state or postcode to query the API. Showing sample data.")
        records = load_sample_data()
    else:
        try:
            records = fetch_properties_cached(token, suburb, state, postcode)
        except Exception as exc:  # pylint: disable=broad-except
            error_message = str(exc)
            records = load_sample_data()

    df = to_dataframe(records)

    # Informational message if falling back
    if use_sample:
        st.info("Using bundled sample data.")
    elif missing_query:
        pass
    elif error_message:
        st.warning(
            "API call failed; showing sample data instead. Details: " + error_message
        )

    if df.empty:
        st.stop()

    # Sidebar filters based on data
    with st.sidebar:
        st.subheader("Filters")
        min_price = int(pd.Series([p for p in df["price"].dropna().tolist() if p >= 0]).min()) if df["price"].notna().any() else 0
        max_price = int(pd.Series([p for p in df["price"].dropna().tolist() if p >= 0]).max()) if df["price"].notna().any() else 2_000_000
        if min_price > max_price:
            min_price, max_price = 0, 2_000_000
        price_range = st.slider("Price range", min_value=min_price, max_value=max_price, value=(min_price, max_price), step=10000)

        bedroom_values = sorted([int(b) for b in df["bedrooms"].dropna().unique() if b == b])  # noqa: E712
        bedrooms_sel = st.multiselect("Bedrooms", options=bedroom_values, default=bedroom_values)

        prop_types = sorted([str(t) for t in df["property_type"].dropna().unique()])
        prop_type_sel = st.multiselect("Property type", options=prop_types, default=prop_types)

    # Apply filters
    filtered = df.copy()
    filtered = filtered[(filtered["price"].fillna(-1) >= price_range[0]) & (filtered["price"].fillna(10**12) <= price_range[1])]
    if bedrooms_sel:
        filtered = filtered[filtered["bedrooms"].isin(bedrooms_sel)]
    if prop_type_sel:
        filtered = filtered[filtered["property_type"].isin(prop_type_sel)]

    # KPIs
    kpi1 = int(len(filtered))
    kpi2 = int(filtered["price"].median()) if filtered["price"].notna().any() else 0
    kpi3 = float(filtered["bedrooms"].median()) if filtered["bedrooms"].notna().any() else 0
    # Days on market (approx): now - listing_date
    if filtered["listing_date"].notna().any():
        days_on_market = (datetime.utcnow() - filtered["listing_date"].dropna()).dt.days.mean()
        kpi4 = round(float(days_on_market), 1)
    else:
        kpi4 = 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Listings", f"{kpi1}")
    c2.metric("Median price", f"${kpi2:,.0f}" if kpi2 else "–")
    c3.metric("Median bedrooms", f"{kpi3:.1f}" if kpi3 else "–")
    c4.metric("Avg days on market", f"{kpi4:.1f}" if kpi4 else "–")

    st.divider()

    # Charts
    col_a, col_b = st.columns(2)
    with col_a:
        if filtered["price"].notna().any():
            fig_price = px.histogram(filtered, x="price", nbins=30, title="Price distribution", labels={"price": "Price ($)"})
            st.plotly_chart(fig_price, use_container_width=True)
        else:
            st.info("No price data available for histogram.")

    with col_b:
        if filtered["property_type"].notna().any():
            type_counts = (
                filtered["property_type"].value_counts()
                .rename_axis("property_type")
                .reset_index(name="count")
            )
            fig_type = px.bar(
                type_counts,
                x="property_type",
                y="count",
                title="Listings by property type",
                labels={"property_type": "Property type", "count": "Count"},
            )
            st.plotly_chart(fig_type, use_container_width=True)
        else:
            st.info("No property type data available for bar chart.")

    st.divider()

    # Map
    map_df = filtered.dropna(subset=["latitude", "longitude"]).copy()
    if not map_df.empty:
        st.subheader("Map of listings")
        initial_view = pdk.ViewState(
            latitude=float(map_df["latitude"].mean()),
            longitude=float(map_df["longitude"].mean()),
            zoom=11,
        )
        layer = pdk.Layer(
            "ScatterplotLayer",
            data=map_df,
            get_position="[longitude, latitude]",
            get_fill_color="[200, 30, 0, 160]",
            get_radius=30,
            pickable=True,
        )
        tooltip = {
            "html": "<b>{address}</b><br/>{suburb} {state} {postcode}<br/>${price}",
            "style": {"backgroundColor": "steelblue", "color": "white"},
        }
        st.pydeck_chart(pdk.Deck(map_style=None, initial_view_state=initial_view, layers=[layer], tooltip=tooltip))
    else:
        st.info("No geocoded coordinates available to display the map.")

    st.divider()

    # Data table and download
    st.subheader("Listings")
    display_cols = [
        "address",
        "suburb",
        "state",
        "postcode",
        "price",
        "bedrooms",
        "bathrooms",
        "car_spaces",
        "property_type",
        "listing_date",
        "agency",
        "url",
    ]
    st.dataframe(filtered[display_cols], use_container_width=True, hide_index=True)

    csv = filtered[display_cols].to_csv(index=False)
    st.download_button("Download CSV", data=csv, file_name="microburbs_properties.csv", mime="text/csv")

    st.caption(
        "Data source: Microburbs Sandbox For Sale Properties API — "
        "see docs at https://www.microburbs.com.au/report_generator/api/sandbox/suburb/properties"
    )


if __name__ == "__main__":
    main()


