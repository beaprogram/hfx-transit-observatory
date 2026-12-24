from pathlib import Path

import duckdb
import pandas as pd
import pytest

from hfx_transit import report
from hfx_transit.findings import PeakComparison, collect, peak_comparison

SAMPLE_DB = Path(__file__).resolve().parents[1] / "data" / "sample.duckdb"


def _snow(snow_days: int, low: float = 0.09, high: float = 0.18, difference: float = 0.13):
    needed = 3
    return pd.Series(
        {
            "snow_days": snow_days,
            "other_days": 8,
            "otp_snow_days": 0.759,
            "otp_other_days": 0.625,
            "otp_difference": difference,
            "otp_difference_low": low,
            "otp_difference_high": high,
            "median_delay_snow_days_seconds": 150.0,
            "median_delay_other_days_seconds": 60.0,
            "is_thin_sample": snow_days < needed,
            "is_clear_difference": snow_days >= needed and (low > 0 or high < 0),
        }
    )


def _facts(
    preliminary: bool = True, peak: PeakComparison | None = None, snow: pd.Series | None = None
) -> dict:
    settings = pd.Series(
        {
            "min_timepoint_arrivals": 200,
            "min_stop_departures": 200,
            "min_segment_trips": 50,
            "max_segments_per_route": 3,
            "min_usable_up_share": 0.9,
            "collection_end_at": pd.Timestamp("2027-01-31 04:00"),
            "data_until_at": pd.Timestamp("2026-12-21 23:27:51"),
            "is_preliminary": preliminary,
            "snow_day_min_snowfall_cm": 2,
            "min_snow_days": 3,
        }
    )
    summary = pd.Series(
        {
            "first_service_date": pd.Timestamp("2026-12-15"),
            "service_days": 7,
            "trips_observed": 9880,
            "otp_headline": 0.626,
            "otp_excluding_last_stop": 0.691,
            "last_stop_early_share": 0.366,
            "data_coverage": 0.393,
            "data_coverage_excl_gaps": 0.913,
        }
    )
    worst = pd.DataFrame(
        {
            "route_label": ["72 Portland Hills", "9B Herring Cove"],
            "otp_headline": [0.49, 0.492],
            "lateness_share": [0.04, 0.06],
            "event_share": [0.02, 0.03],
            "last_stop_early_share": [0.08, 0.28],
        }
    )
    segments = pd.DataFrame(
        {
            "route_label": ["84 Glendale Express"],
            "from_stop": ["Windmill Rd"],
            "to_stop": ["Marketplace Dr"],
            "median_added_seconds": [233.0],
            "observed_trips": [62],
        }
    )
    stops = pd.DataFrame(
        {
            "stop_name": ["Herring Cove Rd"],
            "median_delay_seconds": [252.0],
            "stddev_delay_seconds": [1008.0],
        }
    )
    weakest = pd.DataFrame({"scheduled_hour": [17, 18], "otp_headline": [0.483, 0.485]})
    return {
        "settings": settings,
        "summary": summary,
        "usable_hours": 64,
        "collected_hours": 146,
        "worst_routes": worst,
        "not_enough_routes": 29,
        "padded_routes": worst.sort_values("last_stop_early_share", ascending=False),
        "early_departures": 0.047,
        "peak": peak,
        "snow": _snow(snow_days=1) if snow is None else snow,
        "weakest_weekday_hours": weakest,
        "segments": segments,
        "stops": stops,
    }


WORSE_AT_PEAK = PeakComparison(0.597, 0.638, -0.054, -0.027, 5000, 9000)
NO_CLEAR_DIFFERENCE = PeakComparison(0.62, 0.63, -0.03, 0.01, 5000, 9000)
BETTER_AT_PEAK = PeakComparison(0.66, 0.62, 0.02, 0.06, 5000, 9000)


def test_memo_fills_every_number_and_says_it_is_preliminary():
    memo = report.memo(_facts(peak=WORSE_AT_PEAK))
    assert "$" not in memo
    assert "\u2014" not in memo.replace("Open Government Licence\u2014Halifax", "")
    assert memo.startswith("# Where to start improving bus reliability (preliminary)\n")
    assert "**Preliminary.** Based on data up to December 21, 2026, 23:27." in memo
    assert "until the end of service on January 30, 2027" in memo
    assert "**62.6% of timepoint arrivals were on time**, 22.4 points below the 85% target" in memo
    assert "cause **10.0% of all minutes late** while carrying 5.0%" in memo
    assert "84 Glendale Express (233 seconds per trip, 62 trips)" not in memo  # route number only
    assert "on route 84 (233 seconds per trip, 62 trips)" in memo
    assert "at most 3 per route. 29 routes do not have enough data yet" in memo
    assert "covers 64 of 146 hours" in memo


def test_memo_after_collection_ends_is_not_marked_preliminary():
    memo = report.memo(_facts(preliminary=False, peak=WORSE_AT_PEAK))
    assert "reliminary" not in memo
    assert "Based on the complete collection period, December 15 to December 21, 2026" in memo


@pytest.mark.parametrize(
    ("peak", "title", "reason"),
    [
        (WORSE_AT_PEAK, "Plan weekday peak running times separately.", "reliably worse"),
        (NO_CLEAR_DIFFERENCE, "Focus on the weakest hours", "cannot show"),
        (BETTER_AT_PEAK, "Look beyond the peak.", "reliably better"),
        (None, "Check reliability by time of day.", "not yet weekday data"),
    ],
)
def test_the_peak_recommendation_follows_the_statistical_check(peak, title, reason):
    peak_title, text = report.peak(_facts(peak=peak))
    assert peak_title.startswith(title)
    assert reason in text
    assert "17:00 (48.3%) and 18:00 (48.5%)" in text


def test_readme_blocks():
    facts = _facts(peak=WORSE_AT_PEAK)
    findings = report.readme_findings(facts)
    assert "| This project, December 15 to December 21, 2026 (preliminary) | 62.6% |" in findings
    assert findings.count("\n- **") == 3
    assert "200 timepoint arrivals" in report.readme_limits(facts)
    assert "`make refresh`" in report.readme_status(facts)


def test_replace_block_keeps_the_rest_and_needs_both_markers():
    text = "a\n<!-- x:start -->\nold\n<!-- x:end -->\nb\n"
    assert report.replace_block(text, "x", "new") == "a\n<!-- x:start -->\nnew\n<!-- x:end -->\nb\n"
    with pytest.raises(ValueError, match="marker"):
        report.replace_block("no markers", "x", "new")


def test_hour_ranges():
    assert report.hour_ranges((7, 8, 15, 16, 17)) == "07:00 to 08:59 and 15:00 to 17:59"


def _events(con: duckdb.DuckDBPyConnection, peak_on_time: float, other_on_time: float) -> str:
    rows = []
    for trip in range(200):
        is_peak = trip % 2 == 0
        hour = 8 if is_peak else 12
        rate = peak_on_time if is_peak else other_on_time
        for stop in range(10):
            rows.append(("weekday", f"t{trip}", hour, stop < 10 * rate))
    con.sql(
        "create table events (day_type varchar, trip_id varchar, scheduled_hour int, "
        "is_on_time_headline boolean)"
    )
    con.executemany("insert into events values (?, ?, ?, ?)", rows)
    return "(select *, date '2026-12-17' as service_date from events)"


def test_peak_comparison_resamples_trips_and_is_repeatable():
    con = duckdb.connect()
    events = _events(con, peak_on_time=0.5, other_on_time=0.8)
    first = peak_comparison(con, events=events, samples=500)
    assert first == peak_comparison(con, events=events, samples=500)
    assert first.peak_rate == pytest.approx(0.5) and first.other_rate == pytest.approx(0.8)
    assert first.is_clear and first.high < 0
    assert first.peak_timepoints == first.other_timepoints == 1000


def test_peak_comparison_without_both_groups_is_none():
    con = duckdb.connect()
    events = _events(con, 0.5, 0.8)
    assert peak_comparison(con, events=f"(select * from {events} where scheduled_hour = 8)") is None


@pytest.mark.skipif(not SAMPLE_DB.exists(), reason="run make build-sample first")
def test_report_renders_from_the_sample_warehouse():
    with duckdb.connect(str(SAMPLE_DB), read_only=True) as con:
        con.sql("set TimeZone = 'America/Halifax'")
        facts = collect(con)
        assert "Enough data now" in report.limits_report(con)
    memo = report.memo(facts)
    assert "$" not in memo and "nan" not in memo


@pytest.mark.parametrize(
    ("snow", "expected"),
    [
        (_snow(0), "No clear snow effect yet: no day in the data had at least 2 cm of snowfall"),
        (_snow(1), "No clear snow effect yet: only 1 day had at least 2 cm of snowfall"),
        (_snow(2), "only 2 days had at least 2 cm"),
        (_snow(4, low=-0.02, high=0.05), "and the 95% interval of the difference (-2.0 to +5.0"),
    ],
)
def test_snow_says_no_clear_effect_until_it_is_clear(snow, expected):
    facts = _facts(snow=snow)
    sentence = report.snow_sentence(facts)
    assert expected in sentence
    assert sentence.startswith("No clear snow effect yet")
    assert "\n5. **Plan for snow days.**" not in report.memo(facts)
    assert f"**Snow days:** {sentence}" in report.readme_findings(facts)


def test_clearly_worse_snow_days_become_recommendation_five():
    facts = _facts(peak=WORSE_AT_PEAK, snow=_snow(4, low=-0.12, high=-0.05, difference=-0.08))
    sentence = report.snow_sentence(facts)
    assert sentence.startswith("On 4 snow days (at least 2 cm of snowfall")
    assert "-8.0 points (95% interval -12.0 to -5.0 points)" in sentence
    assert "2.5 minutes, against 1.0 on other days" in sentence
    assert f"5. **Plan for snow days.** {sentence}" in report.memo(facts)


def test_clearly_better_snow_days_are_reported_but_not_a_recommendation():
    facts = _facts(snow=_snow(4))
    assert report.snow_sentence(facts).startswith("On 4 snow days")
    assert "5. **Plan" not in report.memo(facts)
    assert "**Snow days.** On 4 snow days" in report.memo(facts)


def test_without_weather_data_the_memo_says_so():
    facts = _facts()
    facts["snow"] = None
    assert "no weather data has been loaded" in report.snow_sentence(facts)
