"""Build the small sample dataset that is committed to the repository."""

from __future__ import annotations

import io
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

from .attribution import (
    ATTRIBUTION,
    DISCLAIMER,
    LICENCE_URL,
    WEATHER_ATTRIBUTION,
    WEATHER_LICENCE_URL,
    WEATHER_TERMS,
)
from .config import LOCAL_TZ, PROJECT_ROOT, Settings

SAMPLE_DIR = PROJECT_ROOT / "data" / "sample"


def _read(archive: zipfile.ZipFile, name: str) -> pd.DataFrame:
    return pd.read_csv(
        io.BytesIO(archive.read(name)), dtype=str, keep_default_na=False, encoding="utf-8-sig"
    )


def _epoch(value: str | None, default: int) -> int:
    if value is None:
        return default
    moment = datetime.fromisoformat(value)
    return int((moment if moment.tzinfo else moment.replace(tzinfo=LOCAL_TZ)).timestamp())


def _write_static(source: Path, dest: Path, routes: list[str]) -> set[str]:
    """Copy the schedule for the chosen routes only. Returns the trip ids that were kept."""
    with zipfile.ZipFile(source) as archive:
        tables = {
            name: _read(archive, name)
            for name in archive.namelist()
            if name.endswith(".txt") and name != "shapes.txt"
        }
    unknown = set(routes) - set(tables["routes.txt"]["route_id"])
    if unknown:
        raise ValueError(f"Unknown routes: {', '.join(sorted(unknown))}")

    def keep(name: str, column: str, values) -> None:
        tables[name] = tables[name][tables[name][column].isin(set(values))]

    keep("routes.txt", "route_id", routes)
    keep("trips.txt", "route_id", routes)
    keep("stop_times.txt", "trip_id", tables["trips.txt"]["trip_id"])
    keep("stops.txt", "stop_id", tables["stop_times.txt"]["stop_id"])
    dest.parent.mkdir(parents=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, frame in tables.items():
            archive.writestr(name, frame.to_csv(index=False))
    return set(tables["trips.txt"]["trip_id"])


def write_readme(sample_dir: Path) -> None:
    """Describe the sample from its own files, so the text always matches the data."""
    (archive_path,) = (sample_dir / "static").glob("*.zip")
    with zipfile.ZipFile(archive_path) as archive:
        routes = ", ".join(_read(archive, "routes.txt")["route_id"])
    with duckdb.connect() as con:
        first, last = con.execute(
            "select min(first_seen_at), max(last_seen_at) from read_parquet(?)",
            [str(sample_dir / "realtime" / "trip_updates" / "*" / "*.parquet")],
        ).fetchone()
    start, end = (
        datetime.fromtimestamp(stamp, LOCAL_TZ).strftime("%Y-%m-%d %H:%M")
        for stamp in (first, last)
    )
    (sample_dir / "README.md").write_text(
        f"""# Sample data

A small slice of real data, so the project works without weeks of collection.

- Routes: {routes}
- Realtime data: {start} to {end}, Halifax time
- `static/`: the published schedule, reduced to these routes
- `realtime/`: trip updates, vehicle positions, service alerts and collector gaps
- `weather/`: daily weather at Halifax Stanfield airport from Environment Canada, as published

Load it with `make load-sample`. `make sample` rebuilds this folder, including this file.

The sample is too small to support conclusions about service quality.

## Attribution

{ATTRIBUTION}

Licence: [Open Government Licence, Halifax]({LICENCE_URL})

The data was filtered and reformatted for this project. {DISCLAIMER}

{WEATHER_ATTRIBUTION}
Licence: [Environment and Climate Change Canada data licence]({WEATHER_LICENCE_URL}).
{WEATHER_TERMS}
""",
        encoding="utf-8",
    )


def build_sample(
    settings: Settings,
    routes: list[str],
    start: str | None = None,
    end: str | None = None,
    sample_dir: Path = SAMPLE_DIR,
) -> dict[str, int]:
    """Replace the sample with a slice of the collected data."""
    if sample_dir.resolve() == settings.data_dir:
        raise ValueError("The sample cannot be built from itself. Unset HFX_DATA_DIR first.")
    archives = sorted(settings.static_dir.glob("*.zip"))
    if not archives:
        raise FileNotFoundError("No static schedule found. Run `make fetch-static` first.")

    staging = sample_dir.with_name(f".{sample_dir.name}.building")
    shutil.rmtree(staging, ignore_errors=True)
    trip_ids = _write_static(archives[-1], staging / "static" / archives[-1].name, routes)

    window = (_epoch(start, 0), _epoch(end, 2**40))
    filters = {
        "trip_updates": "trip_id in (select trip_id from kept) and last_seen_at between ? and ?",
        "vehicle_positions": (
            "trip_id in (select trip_id from kept) and feed_timestamp between ? and ?"
        ),
        "alerts": "last_seen_at >= ? and first_seen_at <= ?",
        "gaps": "gap_end >= ? and gap_start <= ?",
    }
    order = {
        "trip_updates": "trip_id, stop_sequence, first_seen_at",
        "vehicle_positions": "vehicle_id, vehicle_timestamp",
        "alerts": "alert_id, first_seen_at",
        "gaps": "gap_start, feed",
    }
    counts = {}
    with duckdb.connect() as con:
        con.register("kept", pd.DataFrame({"trip_id": sorted(trip_ids)}))
        for name, condition in filters.items():
            counts[name] = 0
            folders = sorted((settings.realtime_dir / name).glob("collected_date=*"))
            for folder in folders:
                if not any(folder.glob("*.parquet")):
                    continue
                rows = con.sql(
                    f"select * from read_parquet(?, hive_partitioning = false) "
                    f"where {condition} order by {order[name]}",
                    params=[str(folder / "*.parquet"), *window],
                ).to_arrow_table()
                if rows.num_rows == 0:
                    continue
                dest = staging / "realtime" / name / folder.name / "sample.parquet"
                dest.parent.mkdir(parents=True)
                con.register("selected", rows)
                con.execute(
                    f"copy selected to '{str(dest).replace(chr(39), chr(39) * 2)}' "
                    "(format parquet, compression zstd)"
                )
                con.unregister("selected")
                counts[name] += rows.num_rows
    if counts["trip_updates"] == 0:
        shutil.rmtree(staging)
        raise ValueError(
            "No trip updates match those routes and times. The sample was not changed."
        )
    for path in sorted(settings.weather_dir.glob("climate_daily_*.csv")):
        (staging / "weather").mkdir(exist_ok=True)
        shutil.copy2(path, staging / "weather" / path.name)
    write_readme(staging)
    shutil.rmtree(sample_dir, ignore_errors=True)
    staging.rename(sample_dir)
    return counts
