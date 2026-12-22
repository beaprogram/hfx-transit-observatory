"""Run every dashboard page on every exported dataset, headless, and check what a viewer sees."""

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

DASHBOARD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASHBOARD))

from common import ATTRIBUTION, available_datasets  # noqa: E402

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


@pytest.mark.parametrize("dataset", DATASETS)
def test_overview_shows_the_collection_panel_and_ranks_only_routes_with_enough_data(dataset):
    app = _run(dataset, "views/overview.py")
    assert "When the data was collected" in [header.value for header in app.subheader]
    labels = [metric.label for metric in app.metric]
    assert labels == ["On time", "Median delay", "Least reliable route", "Data coverage"]
    leaderboard = app.dataframe[0].value
    assert (leaderboard.timepoint_events >= 200).all()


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
