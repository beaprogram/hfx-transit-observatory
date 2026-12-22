from pathlib import Path

import duckdb
import pytest

from hfx_transit.coverage_report import render
from hfx_transit.report import replace_block

START, END = "<!-- usable-hours:start -->", "<!-- usable-hours:end -->"


def update_readme(readme: Path, db: Path) -> None:
    with duckdb.connect(str(db), read_only=True) as con:
        con.sql("set TimeZone = 'America/Halifax'")
        readme.write_text(replace_block(readme.read_text(), "usable-hours", render(con)))


def _warehouse(path: Path) -> None:
    with duckdb.connect(str(path)) as con:
        con.sql("create schema marts")
        con.sql("""
            create table marts.agg_collection_hours as
            select * from (values
                ('2026-12-17 10:00'::timestamp, 3600, true, 100, 0, 90),
                ('2026-12-17 11:00'::timestamp, 1800, false, 100, 50, 45)
            ) as t (hour_start_at, collected_seconds, is_usable, scheduled_stop_events,
                    collector_gap_events, observed_stop_events)
        """)
        con.sql("""
            create table marts.agg_usable_hours_by_hour_of_day as
            select * from (values
                (10, 1, 1, 1.0, null, 0.9, 0.9, 1200, false),
                (11, 0, 1, 0.0, null, null, null, 0, true)
            ) as t (hour_of_day, usable_days, days_in_window, usable_share_weekday,
                    usable_share_weekend, data_coverage, data_coverage_excl_gaps,
                    timepoint_events, is_thin_sample)
        """)
        con.sql("""
            create table marts.agg_usable_hours_by_day as
            select '2026-12-17'::date as local_date, 'Thursday' as day_name, 1.5 as hours_up,
                2.0 as hours_in_window, 1 as usable_hours, 0.675 as data_coverage,
                0.9 as data_coverage_excl_gaps
        """)


def test_tables_replace_only_the_text_between_the_markers(tmp_path):
    db, readme = tmp_path / "w.duckdb", tmp_path / "README.md"
    _warehouse(db)
    readme.write_text(f"# Title\n\n{START}\nold\n{END}\n\nAfter.\n")

    update_readme(readme, db)
    text = readme.read_text()

    assert text.startswith("# Title\n\n") and text.endswith(f"{END}\n\nAfter.\n")
    assert "old" not in text
    assert "**1 of 2 collected hours were usable (50.0%).**" in text
    assert "Raw coverage is 67.5%" in text and "it is 90.0%" in text
    assert "| 10:00 | 1 of 1 | 100% | n/a | 90.0% | 90.0% | 1,200 |" in text
    assert "| 11:00 | 0 of 1 | 0% | n/a | n/a | n/a | 0 (thin) |" in text
    assert "| Dec 17 | Thursday | 1.5 of 2.0 h | 1 | 67.5% | 90.0% |" in text
    assert "Data up to December 17, 2026, 11:30" in text

    update_readme(readme, db)
    assert readme.read_text() == text


def test_missing_markers_are_an_error(tmp_path):
    db, readme = tmp_path / "w.duckdb", tmp_path / "README.md"
    _warehouse(db)
    readme.write_text("# Title\n")
    with pytest.raises(ValueError, match="marker"):
        update_readme(readme, db)
