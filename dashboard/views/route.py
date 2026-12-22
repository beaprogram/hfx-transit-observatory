"""One route in detail: by day, by hour, along the route, its segments and its headways."""

import plotly.graph_objects as go
import streamlit as st
from common import (
    BLUE,
    DAY_TYPE_COLORS,
    current_dataset,
    limits,
    minutes,
    pct,
    query,
    show,
    style,
    target_line,
)

dataset = current_dataset()
SETTINGS = limits(dataset)
MIN_ROUTE = int(SETTINGS.min_timepoint_arrivals)
MIN_STOP = int(SETTINGS.min_stop_departures)
routes = query(
    dataset,
    """
    select reliability.*, routes.route_label
    from agg_route_reliability as reliability
    join dim_routes as routes using (route_id)
    order by reliability.otp_rank nulls last, reliability.timepoint_events desc
    """,
)
ranked_count = int(routes.otp_rank.notna().sum())


def describe(route_id: str) -> str:
    row = routes[routes.route_id == route_id].iloc[0]
    if row.is_thin_sample:
        return f"{row.route_label} (not enough data yet)"
    return f"{row.route_label} (rank {int(row.otp_rank)} of {ranked_count})"


st.title("Route drill-down")
route_id = st.selectbox(
    "Route",
    list(routes.route_id),
    format_func=describe,
    help="Ranked routes first, lowest on-time performance at the top.",
)
route = routes[routes.route_id == route_id].iloc[0]
sql_route = route_id.replace("'", "''")

if route.is_thin_sample:
    st.warning(
        f"Not enough data yet: {int(route.timepoint_events)} timepoint arrivals, fewer than "
        f"{MIN_ROUTE}. This route is not ranked, and its numbers can still change a lot."
    )

tiles = st.columns(4)
tiles[0].metric(
    "On time" + (" (thin)" if route.is_thin_sample else ""),
    pct(route.otp_headline),
    delta=f"{pct(route.otp_excluding_last_stop)} without last stops",
    delta_color="off",
    delta_arrow="off",
    border=True,
)
tiles[1].metric(
    "Rank",
    "Not ranked" if route.is_thin_sample else f"{int(route.otp_rank)} of {ranked_count}",
    delta="1 is the least reliable",
    delta_color="off",
    delta_arrow="off",
    border=True,
)
tiles[2].metric(
    "Median delay",
    minutes(route.median_delay_seconds),
    delta=f"{pct(route.late_share)} over 5 min late",
    delta_color="off",
    delta_arrow="off",
    border=True,
)
tiles[3].metric(
    "Share of all lateness",
    pct(route.lateness_share),
    delta=f"{pct(route.event_share)} of stop events",
    delta_color="off",
    delta_arrow="off",
    border=True,
)


def thin_markers(frame, color: str) -> dict:
    """Filled markers for results with enough data, hollow ones for thin samples."""
    return {
        "size": 9,
        "color": [("white" if thin else color) for thin in frame.is_thin_sample],
        "line": {"color": color, "width": 2},
    }


left, right = st.columns(2)
with left:
    st.subheader("By day")
    daily = query(
        dataset,
        f"select * from agg_route_daily where route_id = '{sql_route}' order by service_date",
    )
    fig = go.Figure(
        go.Scatter(
            x=daily.service_date,
            y=daily.otp_headline,
            mode="lines+markers",
            line={"color": BLUE, "width": 2},
            marker=thin_markers(daily, BLUE),
            customdata=daily[["timepoint_events", "data_coverage_excl_gaps"]],
            hovertemplate=(
                "%{x|%a %b %d}<br>On time %{y:.0%}<br>%{customdata[0]:,} timepoint arrivals"
                "<br>Coverage %{customdata[1]:.0%}<extra></extra>"
            ),
            showlegend=False,
        )
    )
    target_line(fig)
    fig.update_yaxes(range=[0, 1], tickformat=".0%")
    fig.update_xaxes(type="date", tickformat="%b %d", dtick=86_400_000)
    show(style(fig, height=320))
    st.caption(f"Hollow points rest on fewer than {MIN_ROUTE} timepoint arrivals (thin sample).")

with right:
    st.subheader("By hour")
    hourly = query(
        dataset,
        f"""
        select * from agg_route_hour where route_id = '{sql_route}'
        order by day_type, scheduled_hour
        """,
    )
    fig = go.Figure()
    for day_type, frame in hourly.groupby("day_type"):
        color = DAY_TYPE_COLORS[day_type]
        fig.add_trace(
            go.Scatter(
                x=frame.scheduled_hour,
                y=frame.otp_headline,
                name=day_type.capitalize(),
                mode="lines+markers",
                line={"color": color, "width": 2},
                marker=thin_markers(frame, color),
                customdata=frame[["timepoint_events"]],
                hovertemplate=(
                    f"{day_type.capitalize()} %{{x}}:00<br>On time %{{y:.0%}}<br>"
                    "%{customdata[0]:,} timepoint arrivals<extra></extra>"
                ),
            )
        )
    target_line(fig)
    fig.update_yaxes(range=[0, 1], tickformat=".0%")
    fig.update_xaxes(title={"text": "Scheduled hour"}, dtick=2)
    show(style(fig, height=320))
    st.caption("Hollow points are thin samples. The hour is the scheduled departure time.")

st.subheader("Along the route")
along = query(
    dataset,
    f"""
    select along.*, stops.stop_name, along.median_delay_seconds / 60 as median_delay_minutes
    from agg_route_stop_reliability as along
    join dim_stops as stops using (stop_id)
    where along.route_id = '{sql_route}' and not along.is_last_stop
    order by along.direction_id, along.typical_stop_sequence
    """,
)
directions = (
    along.groupby("direction_id").observed_stop_events.sum().sort_values(ascending=False).index
)
if len(directions):
    direction = st.segmented_control(
        "Direction",
        list(directions),
        default=directions[0],
        format_func=lambda d: f"Direction {d}",
        required=True,
    )
    line = along[along.direction_id == direction]
    fig = go.Figure(
        go.Scatter(
            x=line.typical_stop_sequence,
            y=line.median_delay_minutes,
            mode="lines+markers",
            line={"color": BLUE, "width": 2},
            marker=thin_markers(line, BLUE),
            text=line.stop_name,
            customdata=line[["observed_stop_events"]],
            hovertemplate=(
                "%{text}<br>Stop %{x}<br>Median delay %{y:.1f} min<br>"
                "%{customdata[0]:,} observed departures<extra></extra>"
            ),
            showlegend=False,
        )
    )
    fig.add_hline(y=0, line={"color": "#c2c2c2", "width": 1})
    fig.update_xaxes(title={"text": "Stop number along the route"})
    fig.update_yaxes(title={"text": "Median delay (min)"})
    show(style(fig, height=340))
    st.caption(
        f"Hollow points have fewer than {MIN_STOP} observed departures. The last stop is left "
        "out, because the time recorded there is not reliable."
    )

    segments = query(
        dataset,
        f"""
        select segments.*, origin.stop_name as from_stop, destination.stop_name as to_stop
        from agg_segment_reliability as segments
        join dim_stops as origin on origin.stop_id = segments.from_stop_id
        join dim_stops as destination on destination.stop_id = segments.to_stop_id
        where segments.route_id = '{sql_route}' and segments.direction_id = {int(direction)}
        order by segments.median_added_seconds desc
        limit 10
        """,
    )
    st.markdown("**Segments that add the most delay in this direction**")
    st.caption(
        f"A segment needs {int(SETTINGS.min_segment_trips)} observed trips, on a route with "
        "enough data, to count as enough data. Trips is the number behind each segment."
    )
    st.dataframe(
        segments.assign(sample=segments.is_thin_sample.map({True: "thin", False: "enough data"})),
        hide_index=True,
        column_order=[
            "from_stop",
            "to_stop",
            "median_added_seconds",
            "p90_added_seconds",
            "observed_trips",
            "sample",
        ],
        column_config={
            "from_stop": "From",
            "to_stop": "To",
            "median_added_seconds": st.column_config.NumberColumn(
                "Median added (s)", format="%.0f"
            ),
            "p90_added_seconds": st.column_config.NumberColumn("Worst 10% (s)", format="%.0f"),
            "observed_trips": st.column_config.NumberColumn("Trips", format="%d"),
            "sample": "Sample",
        },
    )
else:
    st.info("No observed stops on this route yet.")

st.subheader("Gaps between buses")
headways = query(
    dataset,
    f"select * from agg_route_headway where route_id = '{sql_route}' order by service_date",
)
if len(headways):
    fig = go.Figure(
        go.Scatter(
            x=headways.service_date,
            y=headways.headway_adherence,
            mode="lines+markers",
            line={"color": BLUE, "width": 2},
            marker={"size": 9, "color": BLUE},
            customdata=headways[
                [
                    "mean_scheduled_headway_seconds",
                    "mean_actual_headway_seconds",
                    "headways_measured",
                ]
            ],
            hovertemplate=(
                "%{x|%a %b %d}<br>%{y:.0%} of gaps within 50% of schedule<br>"
                "Scheduled %{customdata[0]:.0f} s, actual %{customdata[1]:.0f} s on average<br>"
                "%{customdata[2]:,} gaps measured<extra></extra>"
            ),
            showlegend=False,
        )
    )
    fig.update_yaxes(range=[0, 1], tickformat=".0%", title={"text": "Headway adherence"})
    fig.update_xaxes(type="date", tickformat="%b %d", dtick=86_400_000)
    show(style(fig, height=300))
    st.caption(
        "Share of gaps between consecutive buses that were within 50% of the scheduled gap. "
        "Measured only for buses due every 15 minutes or more often."
    )
else:
    st.caption(
        "Headway adherence is measured only for buses due every 15 minutes or more often, "
        "which this route does not have."
    )
