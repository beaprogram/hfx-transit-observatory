"""Every number the README and the memo quote, calculated from the dbt marts.

The notebook uses peak_comparison from here too, so its statistical check and the memo always
agree. Nothing here is typed in by hand: rerun `make report` and every number follows the data.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import duckdb
import numpy as np
import pandas as pd

HALIFAX_TARGET = 0.85  # conventional bus, 2025/26 Q1 performance report
HALIFAX_PUBLISHED = 0.72  # April to June 2025, same report
PEAK_HOURS = (7, 8, 15, 16, 17)  # weekday peak, an assumption of this analysis
BOOTSTRAP_SAMPLES = 2000
SEED = 2026
ALL_EVENTS = """(
    select events.*, dates.day_type
    from marts.fct_stop_events as events
    join marts.dim_dates as dates using (service_date)
)"""


@dataclass(frozen=True)
class PeakComparison:
    peak_rate: float
    other_rate: float
    low: float
    high: float
    peak_timepoints: int
    other_timepoints: int

    @property
    def difference(self) -> float:
        return self.peak_rate - self.other_rate

    @property
    def is_clear(self) -> bool:
        """The 95% interval leaves out zero, so the difference is unlikely to be chance."""
        return self.low > 0 or self.high < 0


def peak_comparison(
    con: duckdb.DuckDBPyConnection,
    events: str = ALL_EVENTS,
    peak_hours: tuple[int, ...] = PEAK_HOURS,
    samples: int = BOOTSTRAP_SAMPLES,
    seed: int = SEED,
) -> PeakComparison | None:
    """Weekday peak against other weekday hours, with a 95% interval from resampling trips.

    Stop events on one trip are not independent, so whole trips are resampled. Returns None when
    there is no weekday data for both groups.
    """
    trips = con.sql(f"""
        select
            service_date, trip_id,
            scheduled_hour in ({", ".join(map(str, peak_hours))}) as is_peak,
            count(is_on_time_headline) as timepoints,
            count(*) filter (where is_on_time_headline) as on_time
        from {events}
        where day_type = 'weekday' and is_on_time_headline is not null
        group by all
        order by all
    """).df()
    groups = {flag: frame for flag, frame in trips.groupby("is_peak")}
    if len(groups) < 2:
        return None
    rng = np.random.default_rng(seed)

    def resample(frame: pd.DataFrame) -> np.ndarray:
        picks = rng.integers(0, len(frame), size=(samples, len(frame)))
        on_time = frame.on_time.to_numpy()[picks].sum(axis=1)
        return on_time / frame.timepoints.to_numpy()[picks].sum(axis=1)

    peak, other = groups[True], groups[False]
    low, high = np.quantile(resample(peak) - resample(other), [0.025, 0.975])
    return PeakComparison(
        peak_rate=peak.on_time.sum() / peak.timepoints.sum(),
        other_rate=other.on_time.sum() / other.timepoints.sum(),
        low=float(low),
        high=float(high),
        peak_timepoints=int(peak.timepoints.sum()),
        other_timepoints=int(other.timepoints.sum()),
    )


def _one(con: duckdb.DuckDBPyConnection, sql: str) -> pd.Series:
    return con.sql(sql).df().iloc[0]


def collect(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Every value the report needs, as plain Python values and small data frames."""
    settings = _one(con, "select * from marts.dim_settings")
    summary = _one(con, "select * from marts.agg_system_summary")
    hours = _one(
        con,
        """
        select count(*) as total, count(*) filter (where is_usable) as usable
        from marts.agg_collection_hours
        """,
    )
    routes = con.sql("""
        select reliability.*, routes.route_label
        from marts.agg_route_reliability as reliability
        join marts.dim_routes as routes using (route_id)
        order by reliability.otp_rank nulls last, reliability.route_id
    """).df()
    ranked = routes[routes.otp_rank.notna()]
    worst = ranked.head(10)
    early = _one(
        con,
        f"""
        select avg((departure_delay_seconds < -{int(settings.early_limit_seconds)})::integer)
            as early_departures
        from marts.fct_stop_events
        where is_timepoint and stop_position <> 'last' and event_status = 'observed'
        """,
    )
    weekday_hours = con.sql(f"""
        select
            scheduled_hour,
            sum(timepoint_events) as timepoint_events,
            sum(timepoint_events_on_time) / sum(timepoint_events) as otp_headline
        from marts.agg_route_hour
        where day_type = 'weekday'
        group by scheduled_hour
        having sum(timepoint_events) >= {int(settings.min_timepoint_arrivals)}
        order by otp_headline, scheduled_hour
    """).df()
    segments = con.sql("""
        select segments.*, routes.route_label, origin.stop_name as from_stop,
            destination.stop_name as to_stop
        from marts.agg_segment_reliability as segments
        join marts.dim_routes as routes using (route_id)
        join marts.dim_stops as origin on origin.stop_id = segments.from_stop_id
        join marts.dim_stops as destination on destination.stop_id = segments.to_stop_id
        where segments.delay_rank is not null
        order by segments.delay_rank
    """).df()
    stops = con.sql("""
        select reliability.*, stops.stop_name
        from marts.agg_stop_reliability as reliability
        join marts.dim_stops as stops using (stop_id)
        where reliability.reliability_rank is not null
        order by reliability.reliability_rank, reliability.stop_id
    """).df()
    padded = ranked.sort_values(["last_stop_early_share", "route_id"], ascending=[False, True])
    snow = _one(con, "select * from marts.agg_snow_day_comparison")
    return {
        "settings": settings,
        "summary": summary,
        "usable_hours": int(hours.usable),
        "collected_hours": int(hours.total),
        "routes": routes,
        "ranked_routes": ranked,
        "worst_routes": worst,
        "not_enough_routes": int(routes.is_thin_sample.sum()),
        "padded_routes": padded.head(3),
        "early_departures": float(early.early_departures),
        "peak": peak_comparison(con),
        "snow": snow,
        "weakest_weekday_hours": weekday_hours.head(3),
        "segments": segments,
        "stops": stops,
        "ranked_segment_count": len(segments),
        "segment_count": int(
            con.sql("select count(*) from marts.agg_segment_reliability").fetchall()[0][0]
        ),
    }


def data_until(facts: dict[str, Any]) -> datetime:
    return pd.Timestamp(facts["settings"].data_until_at).to_pydatetime()
