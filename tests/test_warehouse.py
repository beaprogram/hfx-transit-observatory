import zipfile

import duckdb
import pytest

from hfx_transit.guard import StorageGuard
from hfx_transit.schemas import GAPS
from hfx_transit.storage import write_parquet_atomic
from hfx_transit.warehouse import load_warehouse

FILES = {
    "routes.txt": "route_id,route_type\n1,3\n",
    "trips.txt": "route_id,service_id,trip_id\n1,wk,100\n",
    "stops.txt": "stop_id,stop_name\n0042,Main St\n",
    "stop_times.txt": "trip_id,departure_time,stop_id,stop_sequence\n100,25:10:00,0042,1\n",
    "calendar.txt": "service_id,monday\nwk,1\n",
    "calendar_dates.txt": "service_id,date,exception_type\n",
    "feed_info.txt": "feed_version,feed_start_date,feed_end_date\nNov,20261130,20270221\n",
}


def write_schedule(settings, name: str) -> None:
    settings.static_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(settings.static_dir / name, "w") as archive:
        for filename, content in FILES.items():
            archive.writestr(filename, content)


def test_load_keeps_every_schedule_version_and_can_be_rerun(settings):
    write_schedule(settings, "20261216T010000Z_aaaaaaaaaaaa.zip")
    write_schedule(settings, "20270105T010000Z_bbbbbbbbbbbb.zip")
    load_warehouse(settings)
    gap = {"feed": "alerts", "gap_start": 1, "gap_end": 2, "duration_seconds": 1}
    write_parquet_atomic(
        [gap | {"reason": "timeout", "detail": ""}],
        GAPS,
        settings.realtime_dir / "gaps" / "collected_date=2026-12-16" / "part.parquet",
        StorageGuard(settings.data_dir),
    )
    counts = load_warehouse(settings)

    assert counts["static_versions"] == counts["routes"] == 2
    assert counts["collector_gaps"] == 1
    assert counts["rt_trip_updates"] == 0
    with duckdb.connect(str(settings.db_path)) as con:
        rows = con.execute("select distinct stop_id, departure_time from raw.stop_times").fetchall()
    assert rows == [("0042", "25:10:00")]


def test_load_without_a_schedule_explains_what_to_do(settings):
    with pytest.raises(FileNotFoundError, match="make fetch-static"):
        load_warehouse(settings)
