"""Headline numbers, when the data was collected, the route leaderboard and the route x hour map."""

import numpy as np
import plotly.graph_objects as go
import streamlit as st
from common import (
    HALIFAX_TARGET,
    SEQUENTIAL,
    current_dataset,
    has_table,
    limits,
    minutes,
    pct,
    query,
    show,
    style,
    uptime_figure,
)

dataset = current_dataset()
SETTINGS = limits(dataset)
MIN_ROUTE = int(SETTINGS.min_timepoint_arrivals)
summary = query(dataset, "select * from agg_system_summary").iloc[0]
routes = query(
    dataset,
    """
    select reliability.*, routes.route_label
    from agg_route_reliability as reliability
    join dim_routes as routes using (route_id)
    """,
)
ranked = routes[routes.otp_rank.notna()].sort_values("otp_rank")
not_enough = routes[routes.is_thin_sample].sort_values("timepoint_events", ascending=False)
hours = query(dataset, "select * from agg_collection_hours")

st.title("How reliable are Halifax Transit buses?")
st.markdown(
    f"Measured from the public realtime feeds, {summary.first_service_date:%B %d} to "
    f"{summary.last_service_date:%B %d, %Y}: {int(summary.service_days)} service days and "
    f"{int(summary.trips_observed):,} observed trips. Only the time the collector was running "
    "counts."
)

worst = ranked.iloc[0] if len(ranked) else None
tiles = st.columns(4)
tiles[0].metric(
    "On time",
    pct(summary.otp_headline),
    delta=f"{100 * (summary.otp_headline - HALIFAX_TARGET):+.1f} pts vs 85% target",
    delta_color="normal",
    help="Arrivals at timepoints between 1 minute early and 3 minutes late. This is Halifax "
    "Transit's own standard, and its target is 85%.",
    border=True,
)
tiles[1].metric(
    "Median delay",
    minutes(summary.median_delay_seconds),
    delta=f"{pct(summary.late_share)} over 5 min late",
    delta_color="off",
    delta_arrow="off",
    help="The middle value of all departure delays at observed stops. Positive is late. The "
    "smaller number is the share of departures more than 5 minutes late.",
    border=True,
)
tiles[2].metric(
    "Least reliable route",
    f"Route {worst.route_label.split()[0]}" if worst is not None else "n/a",
    delta=f"{pct(worst.otp_headline)} on time" if worst is not None else "not enough data yet",
    delta_color="off",
    delta_arrow="off",
    help=(f"{worst.route_label}. " if worst is not None else "")
    + f"Lowest on-time performance among routes with at least {MIN_ROUTE} timepoint arrivals.",
    border=True,
)
tiles[3].metric(
    "Data coverage",
    pct(summary.data_coverage_excl_gaps),
    delta=f"{pct(summary.data_coverage)} raw",
    delta_color="off",
    delta_arrow="off",
    help="Observed stop events divided by scheduled ones, while the collector was running. The "
    "raw number also counts buses due while it was down.",
    border=True,
)

with st.container(border=True):
    st.subheader("When the data was collected")
    usable = int(hours.is_usable.sum())
    st.markdown(
        "The collector runs on a laptop, so data exists only for the hours it was at home and "
        f"running: **{usable} of {len(hours)} hours** were usable (collector up for at least "
        f"{SETTINGS.min_usable_up_share:.0%} of the hour). Buses due while it was down are left "
        "out, so the gaps do not bias the on-time results. Darker cells mean more of the hour "
        "was collected."
    )
    show(uptime_figure(hours, height=70 + 20 * hours.local_date.nunique()))
    st.page_link(
        "views/coverage.py", label="Usable hours and gap reasons", icon=":material/schedule:"
    )


def snow_panel() -> None:
    """Snow days against other days, or a note when the exports have no snow day data yet."""
    snow = (
        query(dataset, "select * from agg_snow_day_comparison")
        if has_table(dataset, "agg_snow_day_comparison")
        else None
    )
    if (
        snow is None
        or snow.empty
        or "snow_day_min_snowfall_cm" not in SETTINGS
        or "min_snow_days" not in SETTINGS
    ):
        st.subheader("Snow days")
        st.markdown("Snow-day data not available yet.")
        return
    snow = snow.iloc[0]
    snow_days, other_days = int(snow.snow_days), int(snow.other_days)
    cm, needed = int(SETTINGS.snow_day_min_snowfall_cm), int(SETTINGS.min_snow_days)
    st.subheader("Snow days" + (" (thin)" if bool(snow.is_thin_sample) else ""))
    if snow_days + other_days == 0:
        st.markdown("No weather data has been loaded for these dates yet.")
    elif snow_days == 0:
        st.markdown(
            f"No day in the data had at least {cm} cm of snowfall at Halifax Stanfield airport "
            "yet, so there is nothing to compare."
        )
    else:
        snow_tiles = st.columns(3)
        snow_tiles[0].metric(
            "Snow days",
            snow_days,
            delta=f"of {snow_days + other_days} days with weather",
            delta_color="off",
            delta_arrow="off",
            help=f"Service dates with at least {cm} cm of snowfall at Halifax Stanfield airport.",
        )
        snow_tiles[1].metric(
            "On time on snow days",
            pct(snow.otp_snow_days),
            delta=f"{100 * snow.otp_difference:+.1f} pts vs other days",
            delta_color="off",
            delta_arrow="off",
        )
        snow_tiles[2].metric("On time on other days", pct(snow.otp_other_days))
        interval = (
            f"{100 * snow.otp_difference_low:+.1f} to {100 * snow.otp_difference_high:+.1f} points"
        )
        if bool(snow.is_clear_difference):
            verdict = f"The 95% interval of the difference, {interval}, leaves out zero."
        elif snow_days < needed or other_days < needed:
            verdict = (
                f"Fewer than {needed} snow days, so there is no clear snow effect yet: one day's "
                "schedule, traffic and holidays can explain a gap this size."
            )
        else:
            verdict = (
                f"The 95% interval of the difference, {interval}, includes zero, so there is no "
                "clear snow effect yet."
            )
        st.markdown(verdict)
    st.caption(
        f"A snow day has at least {cm} cm of snowfall at Halifax Stanfield airport. On time uses "
        "the headline metric. Weather: based on Environment and Climate Change Canada data."
    )


with st.container(border=True):
    snow_panel()

st.subheader("Route leaderboard")
if len(ranked):
    top10 = ranked.head(10)
    st.markdown(
        f"Routes with at least {MIN_ROUTE} timepoint arrivals, lowest on-time performance first. "
        f"The 10 least reliable cause **{pct(top10.lateness_share.sum())} of all lateness** "
        f"while handling {pct(top10.event_share.sum())} of observed stop events."
    )
    board = ranked.assign(median_delay_minutes=ranked.median_delay_seconds / 60)
    st.dataframe(
        board,
        hide_index=True,
        column_order=[
            "otp_rank",
            "route_label",
            "otp_headline",
            "otp_excluding_last_stop",
            "median_delay_minutes",
            "lateness_share",
            "last_stop_early_share",
            "timepoint_events",
        ],
        column_config={
            "otp_rank": st.column_config.NumberColumn("Rank", format="%d"),
            "route_label": "Route",
            "otp_headline": st.column_config.ProgressColumn(
                "On time", format="percent", min_value=0, max_value=1
            ),
            "otp_excluding_last_stop": st.column_config.NumberColumn(
                "Without last stops", format="percent"
            ),
            "median_delay_minutes": st.column_config.NumberColumn(
                "Median delay (min)", format="%.1f"
            ),
            "lateness_share": st.column_config.NumberColumn(
                "Share of all lateness", format="percent"
            ),
            "last_stop_early_share": st.column_config.NumberColumn(
                "Early at last stop", format="percent"
            ),
            "timepoint_events": st.column_config.NumberColumn("Timepoint arrivals", format="%d"),
        },
        height=388,
    )
else:
    st.info(f"No route has {MIN_ROUTE} timepoint arrivals yet, so there is no ranking.")

if len(not_enough):
    with st.expander(f"Not enough data yet: {len(not_enough)} routes, not ranked"):
        st.caption(
            f"Fewer than {MIN_ROUTE} timepoint arrivals, so these values can still change a lot."
        )
        st.dataframe(
            not_enough,
            hide_index=True,
            column_order=["route_label", "timepoint_events", "otp_headline"],
            column_config={
                "route_label": "Route",
                "timepoint_events": st.column_config.NumberColumn(
                    "Timepoint arrivals", format="%d"
                ),
                "otp_headline": st.column_config.NumberColumn("On time (thin)", format="percent"),
            },
        )

st.subheader("On-time performance by route and hour")
by_hour = query(
    dataset,
    """
    select route_id, day_type, scheduled_hour, otp_headline, timepoint_events, is_thin_sample
    from agg_route_hour
    """,
)
day_type = st.segmented_control(
    "Days", ["weekday", "weekend"], default="weekday", format_func=str.capitalize, required=True
)
size = st.segmented_control("Routes", ["Worst 20", "All ranked"], default="Worst 20", required=True)
shown = ranked if size == "All ranked" else ranked.head(20)
cells = by_hour[(by_hour.day_type == day_type) & by_hour.route_id.isin(shown.route_id)]
if len(cells):
    order = list(shown.route_label)
    labelled = cells.merge(shown[["route_id", "route_label"]], on="route_id")
    otp = labelled.pivot(index="route_label", columns="scheduled_hour", values="otp_headline")
    arrivals = labelled.pivot(
        index="route_label", columns="scheduled_hour", values="timepoint_events"
    )
    sample = labelled.assign(
        note=labelled.is_thin_sample.map({True: " (thin sample)", False: ""})
    ).pivot(index="route_label", columns="scheduled_hour", values="note")
    columns = list(range(24))
    otp, arrivals, sample = (
        frame.reindex(index=order, columns=columns) for frame in (otp, arrivals, sample)
    )
    fig = go.Figure(
        go.Heatmap(
            z=otp.to_numpy(dtype=float),
            x=columns,
            y=order,
            customdata=np.dstack(
                [
                    arrivals.fillna(0).to_numpy(dtype=object),
                    sample.astype(object).fillna("").to_numpy(),
                ]
            ),
            colorscale=SEQUENTIAL,
            zmin=0,
            zmax=1,
            xgap=2,
            ygap=2,
            colorbar={"title": {"text": "On time"}, "tickformat": ".0%", "thickness": 12},
            hovertemplate=(
                "Route %{y}, %{x}:00<br>On time %{z:.0%}<br>"
                "%{customdata[0]:,.0f} timepoint arrivals%{customdata[1]}<extra></extra>"
            ),
        )
    )
    fig.update_yaxes(autorange="reversed", showgrid=False, type="category")
    fig.update_xaxes(showgrid=False, dtick=1, title={"text": "Scheduled hour"})
    show(style(fig, height=100 + 22 * len(order)))
    st.caption(
        "Worst route at the top. Hours are scheduled departure times. Each cell rests on fewer "
        f"data than a whole route, and cells with fewer than {MIN_ROUTE} timepoint arrivals are "
        "marked as thin samples when you point at them. Empty cells had no observed timepoint "
        "arrivals."
    )
else:
    st.info(f"No {day_type} data for ranked routes yet.")
