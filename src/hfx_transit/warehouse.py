"""Load the collected files into DuckDB raw tables. Safe to rerun at any time."""

from __future__ import annotations

import io
import logging
import zipfile
from pathlib import Path

import duckdb
import pandas as pd

from . import schemas
from .config import Settings
from .weather import load_weather

log = logging.getLogger(__name__)

STATIC_TABLES = ("routes", "trips", "stops", "stop_times", "calendar", "calendar_dates")


def _read_table(archive: zipfile.ZipFile, table: str) -> pd.DataFrame:
    """Read one GTFS file as text. Types are set later, in the dbt staging models."""
    return pd.read_csv(
        io.BytesIO(archive.read(f"{table}.txt")),
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )


def _load_static(con: duckdb.DuckDBPyConnection, static_dir: Path) -> dict[str, int]:
    archives = sorted(static_dir.glob("*.zip"))
    if not archives:
        raise FileNotFoundError(f"No static schedule in {static_dir}. Run `make fetch-static`.")
    frames: dict[str, list[pd.DataFrame]] = {table: [] for table in STATIC_TABLES}
    versions = []
    for path in archives:
        # File names look like 20261216T012345Z_0123456789ab.zip.
        fetched, version = path.stem.split("_", 1)
        with zipfile.ZipFile(path) as archive:
            for table in STATIC_TABLES:
                frame = _read_table(archive, table)
                frame.insert(0, "static_version", version)
                frames[table].append(frame)
            info = {}
            if "feed_info.txt" in archive.namelist():
                info = _read_table(archive, "feed_info").iloc[0].to_dict()
        versions.append(
            {
                "static_version": version,
                "fetched_at": pd.to_datetime(fetched, format="%Y%m%dT%H%M%SZ", utc=True),
                "feed_version": info.get("feed_version"),
                "feed_start_date": info.get("feed_start_date"),
                "feed_end_date": info.get("feed_end_date"),
            }
        )
    counts = {}
    all_tables = {table: pd.concat(parts, ignore_index=True) for table, parts in frames.items()}
    all_tables["static_versions"] = pd.DataFrame(versions)
    for table, frame in all_tables.items():
        con.register("incoming", frame)
        con.execute(f"create or replace table raw.{table} as select * from incoming")
        con.unregister("incoming")
        counts[table] = len(frame)
    return counts


def _drop_relation(con: duckdb.DuckDBPyConnection, name: str) -> None:
    """Remove raw.<name> whether it is a table or a view."""
    found = con.execute(
        "select table_type from information_schema.tables "
        "where table_schema = 'raw' and table_name = ?",
        [name],
    ).fetchone()
    if found:
        con.execute(f"drop {'view' if found[0] == 'VIEW' else 'table'} raw.{name}")


def _load_realtime(con: duckdb.DuckDBPyConnection, realtime_dir: Path) -> dict[str, int]:
    """Gaps become a table. The large feeds become views, so new files show up without a reload."""
    counts = {}
    for name, schema in schemas.REALTIME.items():
        relation = "collector_gaps" if name == "gaps" else f"rt_{name}"
        _drop_relation(con, relation)
        pattern = realtime_dir / name / "collected_date=*" / "*.parquet"
        if any((realtime_dir / name).glob("collected_date=*/*.parquet")):
            kind = "table" if name == "gaps" else "view"
            location = str(pattern).replace("'", "''")
            con.execute(
                f"create {kind} raw.{relation} as select * from read_parquet("
                f"'{location}', hive_partitioning = true, "
                "hive_types = {'collected_date': date})"
            )
        else:
            con.register("incoming", schema.empty_table())
            con.execute(
                f"create table raw.{relation} as "
                "select *, null::date as collected_date from incoming"
            )
            con.unregister("incoming")
        counts[relation] = con.execute(f"select count(*) from raw.{relation}").fetchall()[0][0]
    return counts


def load_warehouse(settings: Settings) -> dict[str, int]:
    """Rebuild every raw table in one transaction, so a failure keeps the previous load."""
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(settings.db_path)) as con:
        con.begin()
        try:
            con.execute("create schema if not exists raw")
            counts = _load_static(con, settings.static_dir)
            counts |= _load_realtime(con, settings.realtime_dir)
            counts |= load_weather(con, settings.weather_dir)
            con.commit()
        except Exception:
            con.rollback()
            raise
    return counts
