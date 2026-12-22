"""HFX Transit Reliability Observatory dashboard. Run it with `make dashboard`."""

import streamlit as st
from common import DATASETS, available_datasets, footer, preliminary_banner

st.set_page_config(
    page_title="HFX Transit Reliability Observatory",
    page_icon=":material/directions_bus:",
    layout="wide",
)

choices = available_datasets()
if not choices:
    st.error("No exported data found. Run `make exports` or `make exports-sample` first.")
    footer()
    st.stop()

if st.session_state.get("dataset") not in choices:
    st.session_state["dataset"] = choices[0]
st.sidebar.radio(
    "Data",
    choices,
    format_func=DATASETS.get,
    key="dataset",
    help="The latest snapshot of the collected data, or the small sample included in the repo.",
)

page = st.navigation(
    [
        st.Page("views/overview.py", title="Overview", icon=":material/dashboard:", default=True),
        st.Page("views/stops.py", title="Stops and segments", icon=":material/location_on:"),
        st.Page("views/route.py", title="Route drill-down", icon=":material/route:"),
        st.Page("views/coverage.py", title="Data coverage", icon=":material/schedule:"),
    ]
)
preliminary_banner(st.session_state["dataset"])
page.run()
footer()
