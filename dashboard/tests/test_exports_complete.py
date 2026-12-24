"""Every table the dashboard reads must be exported and committed for both datasets."""

import re
import subprocess
from pathlib import Path

import pytest

DASHBOARD = Path(__file__).resolve().parents[1]
ROOT = DASHBOARD.parent
DATASETS = ["latest", "sample"]
# Table names in SQL after from or join, and names passed to has_table().
TABLE = re.compile(
    r"\b(?:from|join)\s+((?:agg|dim|fct)_[a-z0-9_]+)\b|has_table\([^,]+,\s*\"([a-z0-9_]+)\""
)


def dashboard_tables() -> set[str]:
    tables = set()
    for path in [DASHBOARD / "app.py", DASHBOARD / "common.py", *DASHBOARD.glob("views/*.py")]:
        for match in TABLE.finditer(path.read_text(encoding="utf-8")):
            tables.add(match.group(1) or match.group(2))
    return tables


def test_the_table_list_is_found():
    tables = dashboard_tables()
    assert {"agg_system_summary", "agg_snow_day_comparison", "dim_settings"} <= tables
    assert len(tables) >= 10


@pytest.mark.parametrize("dataset", DATASETS)
def test_every_table_the_dashboard_reads_is_exported(dataset):
    missing = sorted(
        table
        for table in dashboard_tables()
        if not (ROOT / "exports" / dataset / f"{table}.csv").exists()
    )
    assert not missing, f"Missing from exports/{dataset}: {missing}. Run make exports."


@pytest.mark.parametrize("dataset", DATASETS)
def test_every_table_the_dashboard_reads_is_committed(dataset):
    tracked = subprocess.run(
        ["git", "ls-files", f"exports/{dataset}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    missing = sorted(
        table for table in dashboard_tables() if f"exports/{dataset}/{table}.csv" not in tracked
    )
    assert not missing, f"Not committed in exports/{dataset}: {missing}"
