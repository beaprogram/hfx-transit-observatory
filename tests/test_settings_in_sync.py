"""The collector and dbt each need the end of collection, so check they agree."""

import re
from pathlib import Path

from hfx_transit import config

DBT_PROJECT = Path(__file__).resolve().parents[1] / "dbt" / "dbt_project.yml"


def test_dbt_and_the_collector_use_the_same_collection_end(monkeypatch):
    monkeypatch.delenv("HFX_COLLECT_UNTIL", raising=False)
    match = re.search(r'^\s*collection_end:\s*"([^"]+)"', DBT_PROJECT.read_text(), re.MULTILINE)
    assert match, "collection_end is missing from dbt_project.yml"
    assert config._end_at().replace(tzinfo=None).isoformat() == match.group(1)
