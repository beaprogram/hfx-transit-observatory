"""Stop map and the least reliable stops and road segments."""

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from common import (
    DIVERGING,
    MIN_SAMPLE,
    NOT_ENOUGH,
    current_dataset,
    pct,
    query,
    show,
    style,
)

dataset = current_dataset()
stops = query(
    dataset,
    """
    select reliability.*, stops.stop_name, stops.latitude, stops.longitude, stops.routes,
        reliability.median_delay_seconds / 60 as median_delay_minutes,
        reliability.stddev_delay_seconds / 60 as stddev_delay_minutes
    from agg_stop_reliability as reliability
    join dim_stops as stops using (stop_id)
    where stops.latitude is not null
    """,
)
ranked = stops[stops.reliability_rank.notna()].sort_values("reliability_rank")
thin = stops[stops.is_thin_sample]

st.title("Stops and segments")
st.markdown(
    f"Each dot is a stop, colored by its median departure delay: blue is early, grey is on "
    f"schedule, red is late. {len(ranked):,} of {len(stops):,} stops have at least {MIN_SAMPLE} "
    "observed departures and are shown and ranked."
)
show_thin = st.toggle(f"Also show the {len(thin):,} stops without enough data yet", value=False)

fig = px.scatter_map(
    ranked,
    lat="latitude",
    lon="longitude",
    color="median_delay_minutes",
    color_continuous_scale=DIVERGING,
    range_color=[-5, 5],
    hover_name="stop_name",
    custom_data=["median_delay_minutes", "stddev_delay_minutes", "observed_stop_events", "routes"],
    map_style="carto-positron",
    zoom=10.5,
    center={"lat": float(stops.latitude.median()), "lon": float(stops.longitude.median())},
)
fig.update_traces(
    marker={"size": 9},
    hovertemplate=(
        "<b>%{hovertext}</b><br>Median delay %{customdata[0]:.1f} min<br>"
        "Varies by %{customdata[1]:.1f} min (standard deviation)<br>"
        "%{customdata[2]:,} observed departures<br>Routes %{customdata[3]}<extra></extra>"
    ),
)
if show_thin and len(thin):
    fig.add_trace(
        go.Scattermap(
            lat=thin.latitude,
            lon=thin.longitude,
            mode="markers",
            marker={"size": 8, "color": NOT_ENOUGH, "opacity": 0.7},
            name="Not enough data yet",
            text=thin.stop_name,
            customdata=thin[["observed_stop_events"]],
            hovertemplate=(
                "<b>%{text}</b><br>Not enough data yet: %{customdata[0]:,} observed "
                "departures<extra></extra>"
            ),
        )
    )
    # Draw the ranked stops on top, so grey dots never hide them.
    fig.data = (fig.data[1], fig.data[0])
fig.update_layout(
    coloraxis_colorbar={"title": {"text": "Median delay (min)"}, "thickness": 12},
    showlegend=False,
)
show(style(fig, height=560))

st.subheader("Least reliable stops")
st.markdown(
    "Ranked by typical delay and by how much it varies from bus to bus. Both matter to riders: "
    "a stop where buses are always 4 minutes late is easier to plan around than one where they "
    "are sometimes on time and sometimes 10 minutes late."
)
st.dataframe(
    ranked.head(15),
    hide_index=True,
    column_order=[
        "reliability_rank",
        "stop_name",
        "routes",
        "median_delay_minutes",
        "stddev_delay_minutes",
        "otp_secondary",
        "observed_stop_events",
    ],
    column_config={
        "reliability_rank": st.column_config.NumberColumn("Rank", format="%d"),
        "stop_name": "Stop",
        "routes": "Routes",
        "median_delay_minutes": st.column_config.NumberColumn("Median delay (min)", format="%.1f"),
        "stddev_delay_minutes": st.column_config.NumberColumn("Variation (min)", format="%.1f"),
        "otp_secondary": st.column_config.NumberColumn("On time (all stops)", format="percent"),
        "observed_stop_events": st.column_config.NumberColumn("Observed departures", format="%d"),
    },
)

st.subheader("Where buses lose the most time")
segments = query(
    dataset,
    """
    select segments.*, routes.route_label, origin.stop_name as from_stop,
        destination.stop_name as to_stop
    from agg_segment_reliability as segments
    join dim_routes as routes using (route_id)
    join dim_stops as origin on origin.stop_id = segments.from_stop_id
    join dim_stops as destination on destination.stop_id = segments.to_stop_id
    where segments.delay_rank is not null
    order by segments.delay_rank
    limit 15
    """,
)
counts = query(
    dataset,
    "select count(delay_rank) as ranked, count(*) as total from agg_segment_reliability",
).iloc[0]
st.markdown(
    "Delay added between two consecutive stops: the delay at the second stop minus the delay at "
    f"the first. Only segments with at least {MIN_SAMPLE} observed trips, on routes with enough "
    f"data, are ranked: {int(counts.ranked):,} of {int(counts.total):,} so far. The chart shows "
    "the 15 that add the most delay. The stretch into each trip's last stop is left out, because "
    "the time recorded there is not reliable."
)
if len(segments):
    fig = go.Figure(
        go.Bar(
            x=segments.median_added_seconds,
            y=[f"{r.route_label}: {r.from_stop} to {r.to_stop}" for r in segments.itertuples()],
            orientation="h",
            marker={"color": "#c42f30", "cornerradius": 4},
            customdata=segments[["p90_added_seconds", "observed_trips"]],
            text=[f"{v:.0f} s" for v in segments.median_added_seconds],
            textposition="outside",
            cliponaxis=False,
            hovertemplate=(
                "%{y}<br>Median %{x:.0f} s added per trip<br>"
                "Worst 10% of trips: %{customdata[0]:.0f} s<br>"
                "%{customdata[1]:,} observed trips<extra></extra>"
            ),
        )
    )
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(title={"text": "Median seconds added per trip"})
    style(fig, height=80 + 30 * len(segments))
    fig.update_layout(margin={"r": 48})
    show(fig)
    with st.expander("Table"):
        st.dataframe(
            segments,
            hide_index=True,
            column_order=[
                "delay_rank",
                "route_label",
                "from_stop",
                "to_stop",
                "median_added_seconds",
                "p90_added_seconds",
                "observed_trips",
            ],
            column_config={
                "delay_rank": st.column_config.NumberColumn("Rank", format="%d"),
                "route_label": "Route",
                "from_stop": "From",
                "to_stop": "To",
                "median_added_seconds": st.column_config.NumberColumn(
                    "Median added (s)", format="%.0f"
                ),
                "p90_added_seconds": st.column_config.NumberColumn("Worst 10% (s)", format="%.0f"),
                "observed_trips": st.column_config.NumberColumn("Trips", format="%d"),
            },
        )
else:
    st.info(f"No segment has {MIN_SAMPLE} observed trips yet, so there is no ranking.")
st.caption(
    f"{pct(len(ranked) / len(stops) if len(stops) else None)} of stops have enough data to be "
    "ranked. The rest appear on the map with the toggle above."
)
