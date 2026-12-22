"""Write the dbt marts to CSV, for Power BI and for the dashboard."""

from __future__ import annotations

from pathlib import Path

import duckdb

# One row per stop event is too large to share as CSV. Everything else in marts is exported.
SKIPPED = {"fct_stop_events"}


def export_marts(db_path: Path, out_dir: Path) -> dict[str, int]:
    """Write every mart table to out_dir/<table>.csv and return the row count of each.

    Rows are sorted, so an unchanged table gives an identical file. Files of tables that no
    longer exist are removed, so the folder always matches the database.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    with duckdb.connect(str(db_path), read_only=True) as con:
        con.sql("set TimeZone = 'America/Halifax'")
        tables = [
            row[0]
            for row in con.sql("""
                select table_name from information_schema.tables
                where table_schema = 'marts' and table_type = 'BASE TABLE'
                order by table_name
            """).fetchall()
            if row[0] not in SKIPPED
        ]
        if not tables:
            raise ValueError(f"{db_path} has no mart tables. Run the dbt models first.")
        for table in tables:
            target = out_dir / f"{table}.csv"
            partial = target.with_suffix(".csv.tmp")
            con.sql(
                f"copy (select * from marts.{table} order by all) to '{partial}' "
                "(header, delimiter ',')"
            )
            partial.replace(target)
            counts[table] = con.sql(f"select count(*) from marts.{table}").fetchall()[0][0]
    for old in out_dir.glob("*.csv"):
        if old.stem not in counts:
            old.unlink()
    return counts
