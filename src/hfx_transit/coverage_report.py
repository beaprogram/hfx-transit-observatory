"""The usable hours tables for README.md, from the dbt marts. `make report` writes them."""

from __future__ import annotations

import re
from pathlib import Path

import duckdb

DBT_PROJECT = Path(__file__).resolve().parents[2] / "dbt" / "dbt_project.yml"


def _dbt_var(name: str, default: float, project: Path = DBT_PROJECT) -> float:
    """A number from the vars in dbt_project.yml, so the README uses the same limits as dbt."""
    match = re.search(rf"^\s*{name}:\s*([0-9.]+)", project.read_text(), re.MULTILINE)
    return float(match.group(1)) if match else default


def _limits(con: duckdb.DuckDBPyConnection) -> tuple[float, int]:
    """The usable-hour and thin-hour limits: from marts.dim_settings, else dbt_project.yml."""
    has_settings = con.sql("""
        select count(*) from information_schema.tables
        where table_schema = 'marts' and table_name = 'dim_settings'
    """).fetchall()[0][0]
    if has_settings:
        share, arrivals = con.sql(
            "select min_usable_up_share, min_timepoint_arrivals from marts.dim_settings"
        ).fetchall()[0]
        return float(share), int(arrivals)
    return _dbt_var("min_usable_up_share", 0.9), int(_dbt_var("min_timepoint_arrivals", 200))


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:.1f}%"


def _share(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:.0f}%"


def render(con: duckdb.DuckDBPyConnection) -> str:
    """The Markdown that goes between the two markers."""
    limit, thin = _limits(con)
    total = con.sql("""
        select
            count(*) as hours,
            count(*) filter (where is_usable) as usable,
            max(hour_start_at + to_seconds(collected_seconds)) as data_until,
            sum(observed_stop_events) / nullif(sum(scheduled_stop_events), 0) as coverage,
            sum(observed_stop_events)
                / nullif(sum(scheduled_stop_events) - sum(collector_gap_events), 0)
                as coverage_excl_gaps
        from marts.agg_collection_hours
    """).fetchall()[0]
    hours, usable, data_until, coverage, coverage_excl_gaps = total
    if not hours:
        return "No data has been collected yet."
    lines = [
        f"_Data up to {data_until:%B %d, %Y, %H:%M}, updated with `make report`. An hour "
        f"is usable when the collector was up for at least {limit:.0%} of it. Hours with fewer "
        f"than {thin} timepoint arrivals are marked thin: results for them are shown, but are "
        "uncertain._",
        "",
        f"**{usable:,} of {hours:,} collected hours were usable ({_pct(usable / hours)}).** "
        f"Raw coverage is {_pct(coverage)} of scheduled stop events. Without the ones due during "
        f"a collector gap, it is {_pct(coverage_excl_gaps)}.",
        "",
        "| Hour | Usable days | On weekdays | On weekend days | Coverage | Without gaps "
        "| Timepoint arrivals |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in con.sql("""
        select hour_of_day, usable_days, days_in_window, usable_share_weekday,
            usable_share_weekend, data_coverage, data_coverage_excl_gaps, timepoint_events,
            is_thin_sample
        from marts.agg_usable_hours_by_hour_of_day
        order by hour_of_day
    """).fetchall():
        hour, days_usable, days, weekday, weekend, raw, excl, timepoints, is_thin = row
        sample = f"{int(timepoints):,}" + (" (thin)" if is_thin else "")
        lines.append(
            f"| {hour:02d}:00 | {days_usable} of {days} | {_share(weekday)} | {_share(weekend)} "
            f"| {_pct(raw)} | {_pct(excl)} | {sample} |"
        )
    lines += [
        "",
        "<details>",
        "<summary>Usable hours per day</summary>",
        "",
        "| Date | Day | Collector up | Usable hours | Coverage | Without gaps |",
        "|---|---|---|---|---|---|",
    ]
    for row in con.sql("""
        select local_date, day_name, hours_up, hours_in_window, usable_hours, data_coverage,
            data_coverage_excl_gaps
        from marts.agg_usable_hours_by_day
        order by local_date
    """).fetchall():
        day, name, up, window, usable_hours, raw, excl = row
        lines.append(
            f"| {day:%b %d} | {name} | {up:.1f} of {window:.1f} h | {usable_hours} "
            f"| {_pct(raw)} | {_pct(excl)} |"
        )
    lines += ["", "</details>"]
    return "\n".join(lines)
