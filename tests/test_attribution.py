from hfx_transit.attribution import (
    ATTRIBUTION,
    DISCLAIMER,
    LICENCE_URL,
    WEATHER_ATTRIBUTION,
    WEATHER_LICENCE_URL,
)
from hfx_transit.config import PROJECT_ROOT, Settings
from hfx_transit.sample import SAMPLE_DIR, build_sample


def test_official_wording_is_unchanged():
    assert ATTRIBUTION == (
        "Contains information licenced under the Open Government Licence\u2014Halifax."
    )


def test_readmes_show_the_licence_and_disclaimer():
    for folder in (PROJECT_ROOT, SAMPLE_DIR):
        text = (folder / "README.md").read_text(encoding="utf-8")
        assert ATTRIBUTION in text
        assert LICENCE_URL in text
        assert DISCLAIMER in text
        assert WEATHER_ATTRIBUTION in text
        assert WEATHER_LICENCE_URL in text


def test_rebuilding_the_sample_keeps_its_attribution(tmp_path):
    target = tmp_path / "sample"
    counts = build_sample(Settings(data_dir=SAMPLE_DIR), ["1"], sample_dir=target)
    assert counts["trip_updates"] > 0
    assert ATTRIBUTION in (target / "README.md").read_text(encoding="utf-8")
    assert sorted(path.name for path in (target / "weather").iterdir()) == [
        "climate_daily_8202251_2026.csv"
    ]
