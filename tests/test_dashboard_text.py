"""The dashboard has its own environment, so it keeps its own copy of the licence wording."""

from pathlib import Path

from hfx_transit.attribution import ATTRIBUTION, DISCLAIMER, LICENCE_URL

COMMON = Path(__file__).resolve().parents[1] / "dashboard" / "common.py"


def test_dashboard_uses_the_exact_attribution_wording():
    text = COMMON.read_text()
    for wording in (ATTRIBUTION, LICENCE_URL):
        assert f'"{wording}"' in text
    assert "not endorsed by Halifax Regional Municipality" in text
    assert DISCLAIMER.startswith("This project is independent")
