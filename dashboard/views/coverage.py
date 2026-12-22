"""When the collector was running, which hours that covers, and why data is missing."""

import plotly.graph_objects as go
import streamlit as st
from common import (
    BLUE,
    DAY_TYPE_COLORS,
    INK_2,
    current_dataset,
    pct,
    query,
    show,
    style,
    uptime_figure,
)

REASON_LABELS = {
    "laptop_away_or_storage": "Laptop away (SSD disconnected)",
    "laptop_off_or_asleep": "Laptop off or asleep",
    "network": "Network problem",
    "feed": "Feed had no new data",
    "collector": "Collector problem",
    "planned_stop": "Planned stop",
    "other": "Other",
}

dataset = current_dataset()
hours = query(dataset, "select * from agg_collection_hours")
summary = query(dataset, "select * from agg_system_summary").iloc[0]

st.title("Data coverage")
st.markdown(
    "The collector runs on the author's laptop, so coverage follows the times the laptop was at "
    "home, and buses due during a collector gap are left out so the gaps do not bias on-time "
    "results. This page shows which hours the results speak for."
)

usable = int(hours.is_usable.sum())
tiles = st.columns(4)
tiles[0].metric(
    "Usable hours",
    f"{usable} of {len(hours)}",
    delta=f"{pct(usable / len(hours) if len(hours) else None)} of the period",
    delta_color="off",
    delta_arrow="off",
    help="Clock hours in which the collector was up for at least 90% of the time.",
    border=True,
)
tiles[1].metric(
    "Coverage while running",
    pct(summary.data_coverage_excl_gaps),
    help="Observed stop events divided by scheduled ones, leaving out buses due during a gap.",
    border=True,
)
tiles[2].metric(
    "Raw coverage",
    pct(summary.data_coverage),
    help="Observed stop events divided by every scheduled stop event in the period.",
    border=True,
)
tiles[3].metric(
    "Hours lost to gaps",
    f"{hours.gap_seconds.sum() / 3600:,.1f} h",
    help="Time the realtime trip feed was not collected, inside the collection period.",
    border=True,
)

st.subheader("Collector up-time by date and hour")
show(uptime_figure(hours))
st.caption("Darker cells mean more of the hour was collected. Blank cells are outside the period.")

st.subheader("Which hours of the day are covered")
by_hour = query(dataset, "select * from agg_usable_hours_by_hour_of_day order by hour_of_day")
fig = go.Figure()
for day_type, column in [("weekday", "usable_share_weekday"), ("weekend", "usable_share_weekend")]:
    fig.add_trace(
        go.Bar(
            x=by_hour.hour_of_day,
            y=by_hour[column],
            name=f"{day_type.capitalize()}s",
            marker={"color": DAY_TYPE_COLORS[day_type], "cornerradius": 4},
            hovertemplate=f"{day_type.capitalize()}s, %{{x}}:00<br>Usable on %{{y:.0%}} of days"
            "<extra></extra>",
        )
    )
fig.update_layout(barmode="group", bargap=0.25, bargroupgap=0.1)
fig.update_yaxes(range=[0, 1], tickformat=".0%", title={"text": "Share of days usable"})
fig.update_xaxes(dtick=1, title={"text": "Hour of day"})
show(style(fig, height=320))
with st.expander("Table: usable hours by hour of day"):
    st.dataframe(
        by_hour.assign(sample=by_hour.is_thin_sample.map({True: "thin", False: "enough data"})),
        hide_index=True,
        column_order=[
            "hour_of_day",
            "usable_days",
            "days_in_window",
            "usable_share_weekday",
            "usable_share_weekend",
            "data_coverage",
            "data_coverage_excl_gaps",
            "timepoint_events",
            "sample",
        ],
        column_config={
            "hour_of_day": st.column_config.NumberColumn("Hour", format="%02d:00"),
            "usable_days": st.column_config.NumberColumn("Usable days", format="%d"),
            "days_in_window": st.column_config.NumberColumn("Days", format="%d"),
            "usable_share_weekday": st.column_config.NumberColumn("Weekdays", format="percent"),
            "usable_share_weekend": st.column_config.NumberColumn("Weekend days", format="percent"),
            "data_coverage": st.column_config.NumberColumn("Raw coverage", format="percent"),
            "data_coverage_excl_gaps": st.column_config.NumberColumn(
                "Without gaps", format="percent"
            ),
            "timepoint_events": st.column_config.NumberColumn("Timepoint arrivals", format="%d"),
            "sample": "Sample",
        },
    )

st.subheader("Usable hours per day")
days = query(dataset, "select * from agg_usable_hours_by_day order by local_date")
st.dataframe(
    days,
    hide_index=True,
    column_order=[
        "local_date",
        "day_name",
        "hours_up",
        "hours_in_window",
        "usable_hours",
        "data_coverage",
        "data_coverage_excl_gaps",
    ],
    column_config={
        "local_date": st.column_config.DateColumn("Date", format="ddd MMM D"),
        "day_name": "Day",
        "hours_up": st.column_config.NumberColumn("Hours up", format="%.1f"),
        "hours_in_window": st.column_config.NumberColumn("Hours in period", format="%.1f"),
        "usable_hours": st.column_config.NumberColumn("Usable hours", format="%d"),
        "data_coverage": st.column_config.NumberColumn("Raw coverage", format="percent"),
        "data_coverage_excl_gaps": st.column_config.NumberColumn("Without gaps", format="percent"),
    },
)

st.subheader("Why data is missing")
gaps = query(
    dataset,
    """
    select reason_group, sum(duration_seconds) / 3600 as hours, count(*) as gaps
    from fct_collector_gaps
    where feed = 'trip_updates'
    group by reason_group
    order by hours desc
    """,
)
if len(gaps):
    labels = [REASON_LABELS.get(group, group) for group in gaps.reason_group]
    fig = go.Figure(
        go.Bar(
            x=gaps.hours,
            y=labels,
            orientation="h",
            marker={"color": BLUE, "cornerradius": 4},
            text=[f"{h:,.1f} h" for h in gaps.hours],
            textposition="outside",
            textfont={"color": INK_2},
            cliponaxis=False,
            customdata=gaps[["gaps"]],
            hovertemplate="%{y}<br>%{x:,.1f} hours in %{customdata[0]} gaps<extra></extra>",
        )
    )
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(title={"text": "Hours without trip updates"})
    show(style(fig, height=80 + 40 * len(gaps)))
    with st.expander("Every logged gap"):
        st.dataframe(
            query(
                dataset,
                """
                select feed, gap_start_at, gap_end_at, duration_seconds / 60 as minutes, reason
                from fct_collector_gaps
                order by gap_start_at, feed
                """,
            ),
            hide_index=True,
            column_config={
                "feed": "Feed",
                "gap_start_at": st.column_config.DatetimeColumn("Start", format="ddd MMM D HH:mm"),
                "gap_end_at": st.column_config.DatetimeColumn("End", format="ddd MMM D HH:mm"),
                "minutes": st.column_config.NumberColumn("Minutes", format="%.0f"),
                "reason": "Reason",
            },
        )
else:
    st.info("No collector gaps were logged in this dataset.")
