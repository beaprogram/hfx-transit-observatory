"""Run every dashboard page on every exported dataset, headless, and check what a viewer sees."""

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

DASHBOARD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASHBOARD))

from common import (  # noqa: E402
    ATTRIBUTION,
    WEATHER_ATTRIBUTION,
    available_datasets,
    limits,
    query,
)

PAGES = ["views/overview.py", "views/stops.py", "views/route.py", "views/coverage.py"]
DATASETS = available_datasets()


def _run(dataset: str, page: str) -> AppTest:
    app = AppTest.from_file(str(DASHBOARD / "app.py"), default_timeout=120)
    app.session_state["dataset"] = dataset
    app.run()
    app.switch_page(page)
    app.run()
    return app


def _text(app: AppTest) -> str:
    return " ".join(
        [element.value for element in app.caption] + [element.value for element in app.markdown]
    )


def test_both_datasets_are_exported():
    assert DATASETS == ["latest", "sample"]


@pytest.mark.parametrize("dataset", DATASETS)
@pytest.mark.parametrize("page", PAGES)
def test_every_page_runs_and_shows_the_attribution(dataset, page):
    app = _run(dataset, page)
    assert not app.exception, app.exception
    assert ATTRIBUTION in _text(app)
    assert "not endorsed by Halifax Regional Municipality" in _text(app)
    assert WEATHER_ATTRIBUTION in _text(app)


@pytest.mark.parametrize("dataset", DATASETS)
def test_overview_shows_the_collection_panel_and_ranks_only_routes_with_enough_data(dataset):
    app = _run(dataset, "views/overview.py")
    assert "When the data was collected" in [header.value for header in app.subheader]
    labels = [metric.label for metric in app.metric]
    assert labels[:4] == ["On time", "Median delay", "Least reliable route", "Data coverage"]
    leaderboard = app.dataframe[0].value
    assert (leaderboard.timepoint_events >= limits(dataset).min_timepoint_arrivals).all()


@pytest.mark.parametrize("dataset", DATASETS)
def test_a_route_without_enough_data_is_labelled_and_not_ranked(dataset):
    app = _run(dataset, "views/route.py")
    box = app.selectbox[0]
    thin = [option for option in box.options if "not enough data yet" in option]
    if not thin:
        pytest.skip("every route has enough data")
    box.select_index(box.options.index(thin[0]))
    app.run()
    assert not app.exception, app.exception
    assert app.warning and "Not enough data yet" in app.warning[0].value
    assert app.metric[1].value == "Not ranked"


@pytest.mark.parametrize("dataset", DATASETS)
@pytest.mark.parametrize("page", PAGES)
def test_every_page_says_when_the_numbers_are_preliminary(dataset, page):
    app = _run(dataset, page)
    banners = [box.value for box in app.info if box.value.startswith("**Preliminary.**")]
    assert len(banners) == (1 if limits(dataset).is_preliminary else 0)


@pytest.mark.parametrize("dataset", DATASETS)
def test_segments_show_their_trip_counts_and_the_full_list(dataset):
    app = _run(dataset, "views/stops.py")
    settings = limits(dataset)
    assert "All segments" in [header.value for header in app.subheader]
    full = app.dataframe[-1].value
    assert (full.observed_trips >= settings.min_segment_trips).all()
    assert not full.is_thin_sample.any()
    assert "observed_trips" in app.dataframe[-2].value.columns  # the ranking table
    ranking = app.dataframe[-2].value
    assert ranking.groupby("route_id").size().max() <= settings.max_segments_per_route


@pytest.mark.parametrize("dataset", DATASETS)
def test_overview_shows_the_snow_day_panel_and_marks_it_thin(dataset):
    app = _run(dataset, "views/overview.py")
    snow = query(dataset, "select * from agg_snow_day_comparison").iloc[0]
    headers = [header.value for header in app.subheader]
    expected = "Snow days (thin)" if snow.is_thin_sample else "Snow days"
    assert expected in headers
    if snow.snow_days and not snow.is_clear_difference:
        assert "no clear snow effect yet" in _text(app)
