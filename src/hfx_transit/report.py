"""Write the memo and the generated parts of the README from the marts: `make report`."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from string import Template
from typing import Any

import duckdb
import pandas as pd

from .coverage_report import render as render_usable_hours
from .findings import HALIFAX_PUBLISHED, HALIFAX_TARGET, PEAK_HOURS, collect, data_until

TEMPLATE = Path(__file__).resolve().parents[2] / "docs" / "templates" / "memo.md"


def pct(value: float | None) -> str:
    return "n/a" if value is None or pd.isna(value) else f"{100 * value:.1f}%"


def points(value: float) -> str:
    return f"{100 * value:+.1f}"


def join(items: list[str]) -> str:
    """['a', 'b', 'c'] becomes 'a, b and c'."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def hour_ranges(hours: tuple[int, ...] | list[int]) -> str:
    runs: list[list[int]] = []
    for hour in sorted(hours):
        if runs and hour == runs[-1][1] + 1:
            runs[-1][1] = hour
        else:
            runs.append([hour, hour])
    return join([f"{a:02d}:00 to {b:02d}:59" for a, b in runs])


def _day(value: Any) -> str:
    return f"{pd.Timestamp(value):%B} {pd.Timestamp(value).day}"


def last_service_day(facts: dict[str, Any]) -> str:
    end = pd.Timestamp(facts["settings"].collection_end_at) - timedelta(hours=6)
    return f"{_day(end)}, {end.year}"


def period(facts: dict[str, Any]) -> str:
    summary = facts["summary"]
    until = data_until(facts)
    return (
        f"{_day(summary.first_service_date)} to {_day(until)}, {until.year} "
        f"({int(summary.service_days)} service days, {int(summary.trips_observed):,} observed "
        "trips)"
    )


def is_preliminary(facts: dict[str, Any]) -> bool:
    return bool(facts["settings"].is_preliminary)


def status_note(facts: dict[str, Any]) -> str:
    until = data_until(facts)
    if is_preliminary(facts):
        return (
            f"> **Preliminary.** Based on data up to {_day(until)}, {until.year}, "
            f"{until:%H:%M}. Collection runs until the end of service on "
            f"{last_service_day(facts)}, and every number here will be recalculated when it ends."
        )
    return f"> Based on the complete collection period, {period(facts)}."


def routes_text(facts: dict[str, Any]) -> str:
    worst = facts["worst_routes"]
    if worst.empty:
        return "No route has enough data to be ranked yet."
    top = [f"{r.route_label} ({pct(r.otp_headline)} on time)" for r in worst.head(3).itertuples()]
    return (
        f"The {len(worst)} least reliable routes with enough data cause "
        f"**{pct(worst.lateness_share.sum())} of all minutes late** while carrying "
        f"{pct(worst.event_share.sum())} of observed stop events. Start with {join(top)}: "
        "compare their scheduled running times with the observed ones, segment by segment."
    )


def padding_text(facts: dict[str, Any]) -> str:
    summary, padded = facts["summary"], facts["padded_routes"]
    text = (
        f"**{pct(summary.last_stop_early_share)} of arrivals at the last stop were more than 1 "
        "minute early**, so many schedules hold more time at the end of the trip than buses need. "
        f"Without last stops, on-time performance would be {pct(summary.otp_excluding_last_stop)}."
    )
    if not padded.empty:
        listed = [f"{r.route_label} ({pct(r.last_stop_early_share)})" for r in padded.itertuples()]
        text += f" The most padded routes with enough data are {join(listed)}."
    return text + (
        f" Departures more than 1 minute early before the last stop are less common "
        f"({pct(facts['early_departures'])}), so moving that spare time to the stretches in "
        "recommendation 4 would raise on-time performance without making buses leave early."
    )


def peak(facts: dict[str, Any]) -> tuple[str, str]:
    comparison, weakest = facts["peak"], facts["weakest_weekday_hours"]
    hours_text = (
        " The weakest weekday hours with enough data are "
        + join([f"{r.scheduled_hour:02d}:00 ({pct(r.otp_headline)})" for r in weakest.itertuples()])
        + "."
        if not weakest.empty
        else ""
    )
    if comparison is None:
        return (
            "Check reliability by time of day.",
            "There is not yet weekday data for both peak and other hours." + hours_text,
        )
    numbers = (
        f"At weekday peak hours ({hour_ranges(PEAK_HOURS)}), {pct(comparison.peak_rate)} of "
        f"timepoint arrivals were on time, against {pct(comparison.other_rate)} at other weekday "
        f"hours: {points(comparison.difference)} points (95% interval {points(comparison.low)} to "
        f"{points(comparison.high)})."
    )
    if comparison.is_clear and comparison.difference < 0:
        return (
            "Plan weekday peak running times separately.",
            numbers + " The interval leaves out zero, so the peak is reliably worse." + hours_text,
        )
    if comparison.is_clear:
        return (
            "Look beyond the peak.",
            numbers
            + " Peak hours are reliably better, so the weakest service is elsewhere."
            + hours_text,
        )
    return (
        "Focus on the weakest hours, not the peak as a whole.",
        numbers
        + " The interval includes zero, so the data cannot show that the peak is worse."
        + hours_text,
    )


def segments_text(facts: dict[str, Any]) -> str:
    segments, stops = facts["segments"], facts["stops"]
    if segments.empty:
        text = "No stretch of road has enough observed trips to be ranked yet."
    else:
        listed = [
            f"{r.from_stop} to {r.to_stop} on route {r.route_label.split()[0]} "
            f"({r.median_added_seconds:.0f} seconds per trip, {int(r.observed_trips)} trips)"
            for r in segments.head(3).itertuples()
        ]
        text = f"Buses lose the most time between {join(listed)}."
    if not stops.empty:
        stop = stops.iloc[0]
        text += (
            f" The least reliable stop is {stop.stop_name}, where the median bus is "
            f"{stop.median_delay_seconds / 60:.1f} minutes late and the delay varies by "
            f"{stop.stddev_delay_seconds / 60:.1f} minutes."
        )
    return text + (
        " These are the places to test transit signal priority, queue jumps or longer scheduled "
        "running times."
    )


def _days(count: int, word: str = "day") -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


def snow_sentence(facts: dict[str, Any]) -> str:
    """One sentence on snow days: the result when it is clear, otherwise why it is not yet."""
    snow, settings = facts["snow"], facts["settings"]
    cm, needed = int(settings.snow_day_min_snowfall_cm), int(settings.min_snow_days)
    where = f"at least {cm} cm of snowfall at Halifax Stanfield airport"
    if snow is None or int(snow.snow_days) + int(snow.other_days) == 0:
        return (
            "No clear snow effect yet: no weather data has been loaded for the collection period."
        )
    snow_days, other_days = int(snow.snow_days), int(snow.other_days)
    if snow_days == 0:
        return f"No clear snow effect yet: no day in the data had {where}."
    rates = (
        f"{pct(snow.otp_snow_days)} of timepoint arrivals were on time, against "
        f"{pct(snow.otp_other_days)} on other days"
    )
    if snow_days < needed or other_days < needed:
        short = (
            f"only {_days(snow_days)} had {where}"
            if snow_days < needed
            else f"only {_days(other_days)} had less snow"
        )
        return (
            f"No clear snow effect yet: {short}, fewer than the {needed} needed for a fair "
            f"comparison (on {'that day' if snow_days == 1 else 'those days'} {rates})."
        )
    interval = f"{points(snow.otp_difference_low)} to {points(snow.otp_difference_high)} points"
    if not bool(snow.is_clear_difference):
        return (
            f"No clear snow effect yet: on {_days(snow_days, 'snow day')} ({where}), {rates}, "
            f"and the 95% interval of the difference ({interval}) includes zero."
        )
    return (
        f"On {_days(snow_days, 'snow day')} ({where}), {rates}: "
        f"{points(snow.otp_difference)} points (95% interval {interval}). The median delay was "
        f"{snow.median_delay_snow_days_seconds / 60:.1f} minutes, against "
        f"{snow.median_delay_other_days_seconds / 60:.1f} on other days."
    )


def is_snow_worse(facts: dict[str, Any]) -> bool:
    snow = facts["snow"]
    return snow is not None and bool(snow.is_clear_difference) and float(snow.otp_difference) < 0


def memo_snow(facts: dict[str, Any]) -> str:
    """Recommendation 5 when snow days are clearly worse, otherwise one sentence after the list."""
    if is_snow_worse(facts):
        return (
            f"5. **Plan for snow days.** {snow_sentence(facts)} Prepare snow day running times "
            "for the routes in recommendation 1, and make clearing the stretches in "
            "recommendation 4 a priority."
        )
    return f"**Snow days.** {snow_sentence(facts)}"


def memo(facts: dict[str, Any]) -> str:
    settings, summary = facts["settings"], facts["summary"]
    peak_title, peak_text = peak(facts)
    not_enough = facts["not_enough_routes"]
    template = TEMPLATE.read_text().split("\n", 1)[1]  # drop the comment for editors
    return Template(template).substitute(
        title_suffix=" (preliminary)" if is_preliminary(facts) else "",
        period=period(facts),
        status_note=status_note(facts),
        otp=pct(summary.otp_headline),
        gap_to_target=f"{100 * (HALIFAX_TARGET - summary.otp_headline):.1f}",
        target=pct(HALIFAX_TARGET).replace(".0", ""),
        published=pct(HALIFAX_PUBLISHED).replace(".0", ""),
        routes_text=routes_text(facts),
        padding_text=padding_text(facts),
        peak_title=peak_title,
        peak_text=peak_text,
        segments_text=segments_text(facts),
        snow_text=memo_snow(facts),
        snow_cm=int(facts["settings"].snow_day_min_snowfall_cm),
        usable_hours=facts["usable_hours"],
        collected_hours=facts["collected_hours"],
        coverage_text=(
            f"While it was running, {pct(summary.data_coverage_excl_gaps)} of scheduled stop "
            f"events were observed ({pct(summary.data_coverage)} of all scheduled stop events)."
        ),
        min_route=int(settings.min_timepoint_arrivals),
        min_stop=int(settings.min_stop_departures),
        min_segment=int(settings.min_segment_trips),
        max_per_route=int(settings.max_segments_per_route),
        not_enough_text=(
            f"{not_enough} routes do not have enough data yet and are not ranked."
            if not_enough
            else "Every route has enough data."
        ),
    )


def readme_status(facts: dict[str, Any]) -> str:
    return status_note(facts) + (
        " The findings, the memo and the dashboard are recalculated from the data with "
        "`make refresh`."
    )


def readme_findings(facts: dict[str, Any]) -> str:
    summary, worst, padded = facts["summary"], facts["worst_routes"], facts["padded_routes"]
    label = "preliminary" if is_preliminary(facts) else "final"
    source = "[2025/26 Q1 performance report](https://cdn.halifax.ca/media/92630)"
    lines = [
        "| Measure | On time | Source |",
        "|---|---|---|",
        f"| Halifax Transit target, conventional bus | 85% | {source} |",
        f"| Halifax Transit published result, April to June 2025 | 72% | {source} |",
        f"| This project, {period(facts).split(' (')[0]} ({label}) | "
        f"{pct(summary.otp_headline)} | `marts.agg_system_summary` |",
        "",
        "The time periods differ, so a gap between them is not proof of a change in service.",
        "",
        f"- **{pct(summary.otp_headline)} of timepoint arrivals were on time** by Halifax "
        f"Transit's own standard, {100 * (HALIFAX_TARGET - summary.otp_headline):.1f} points below "
        "its 85% target.",
    ]
    if not worst.empty:
        first = worst.iloc[0]
        lines.append(
            f"- **The {len(worst)} least reliable routes cause "
            f"{pct(worst.lateness_share.sum())} of all minutes late** while carrying "
            f"{pct(worst.event_share.sum())} of observed stop events. The least reliable is "
            f"{first.route_label}, at {pct(first.otp_headline)} on time."
        )
    lines.append(
        f"- **{pct(summary.last_stop_early_share)} of arrivals at the last stop were more than a "
        "minute early**, a sign of spare time in the schedule. Without last stops, on-time "
        f"performance would be {pct(summary.otp_excluding_last_stop)}."
        + (
            f" The most padded route with enough data is {padded.iloc[0].route_label}."
            if not padded.empty
            else ""
        )
    )
    lines += [
        "",
        f"**Snow days:** {snow_sentence(facts)}",
        "",
        "The recommendations that follow from these are in [docs/memo.md](docs/memo.md).",
    ]
    return "\n".join(lines)


def readme_limits(facts: dict[str, Any]) -> str:
    settings = facts["settings"]
    return (
        f"Current limits: a route or an hour needs {int(settings.min_timepoint_arrivals)} "
        f"timepoint arrivals, a stop {int(settings.min_stop_departures)} observed departures and "
        f"a segment {int(settings.min_segment_trips)} observed trips. The segment ranking shows "
        f"at most {int(settings.max_segments_per_route)} segments per route. An hour is usable "
        f"when the collector was up for {pct(settings.min_usable_up_share).replace('.0', '')} "
        f"of it. A snow day has at least {int(settings.snow_day_min_snowfall_cm)} cm of snowfall, "
        f"and the snow day comparison needs {int(settings.min_snow_days)} snow days. "
        "`make limits-report` shows how many routes, stops and segments each limit ranks."
    )


def replace_block(text: str, name: str, body: str) -> str:
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"The README needs exactly one {start} and one {end} marker")
    before, rest = text.split(start)
    _, after = rest.split(end)
    return f"{before}{start}\n{body}\n{end}{after}"


def write_report(db_path: Path, readme: Path, memo_path: Path) -> None:
    with duckdb.connect(str(db_path), read_only=True) as con:
        con.sql("set TimeZone = 'America/Halifax'")
        facts = collect(con)
        blocks = {
            "status": readme_status(facts),
            "limits": readme_limits(facts),
            "findings": readme_findings(facts),
            "usable-hours": render_usable_hours(con),
        }
    text = readme.read_text()
    for name, body in blocks.items():
        text = replace_block(text, name, body)
    readme.write_text(text)
    memo_path.write_text(memo(facts))


def limits_report(con: duckdb.DuckDBPyConnection) -> str:
    """How many routes, stops and segments each limit ranks now, and at half and double it."""
    settings = con.sql("select * from marts.dim_settings").df().iloc[0]
    route_limit = int(settings.min_timepoint_arrivals)
    ranked_routes = f"""route_id in (
        select route_id from marts.agg_route_reliability
        where timepoint_events >= {route_limit})"""
    checks = [
        (
            "Routes",
            "min_timepoint_arrivals",
            "timepoint_events",
            "marts.agg_route_reliability",
            "true",
        ),
        (
            "Stops",
            "min_stop_departures",
            "observed_stop_events",
            "marts.agg_stop_reliability",
            "true",
        ),
        (
            "Segments",
            "min_segment_trips",
            "observed_trips",
            "marts.agg_segment_reliability",
            ranked_routes,
        ),
    ]
    lines = [
        f"{'':<10}{'Limit':<24}{'Value':>6}{'Enough data now':>18}{'At half':>9}{'At double':>11}",
    ]
    for label, name, column, table, condition in checks:
        value = int(settings[name])
        counts = [
            con.sql(
                f"select count(*) from {table} where {column} >= {limit} and {condition}"
            ).fetchall()[0][0]
            for limit in (value, value // 2, value * 2)
        ]
        total = con.sql(f"select count(*) from {table}").fetchall()[0][0]
        now = f"{counts[0]:,} of {total:,}"
        lines.append(f"{label:<10}{name:<24}{value:>6}{now:>18}{counts[1]:>9,}{counts[2]:>11,}")
    lines += [
        "",
        f"Segments count only on routes with at least {route_limit} timepoint arrivals, and the "
        f"ranking shows at most {int(settings.max_segments_per_route)} per route.",
        "The limits are set in dbt/dbt_project.yml.",
    ]
    return "\n".join(lines)
