"""Data access, styling and shared page parts for every dashboard page.

The dashboard reads only the CSV exports of the dbt marts (exports/<dataset>/*.csv), so it runs
anywhere without the collected data or the warehouse. `make exports` refreshes them.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

EXPORTS = Path(__file__).resolve().parents[1] / "exports"
DATASETS = {
    "latest": "Latest snapshot",
    "sample": "Sample: December 17, five routes",
}
# Columns that look like numbers but are identifiers, so they must stay text.
TEXT_COLUMNS = {"route_id", "stop_id", "from_stop_id", "to_stop_id", "trip_id", "static_version"}

# Official wording. Keep the em dash and the spelling "licenced" exactly as they are.
ATTRIBUTION = "Contains information licenced under the Open Government Licence—Halifax."
LICENCE_URL = "https://data-hrm.hub.arcgis.com/pages/open-data-licence"
WEATHER_ATTRIBUTION = "Weather: based on Environment and Climate Change Canada data."
WEATHER_LICENCE_URL = "https://climate.weather.gc.ca/prods_servs/attachment1_e.html"
DISCLAIMER = (
    "This project is independent and is not endorsed by Halifax Regional Municipality "
    "or Halifax Transit."
)

HALIFAX_TARGET = 0.85  # conventional bus, 2025/26 Q1 performance report

# Colors from the validated default palette of the data visualization guide. Weekday and weekend
# are categorical slots 1 and 2. Magnitudes use one blue ramp. Delay uses a blue (early) to red
# (late) diverging scale with a grey midpoint. Grey marks results without enough data.
BLUE, ORANGE = "#257de0", "#f47230"
NOT_ENOUGH = "#9c9c9c"
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
DAY_TYPE_COLORS = {"weekday": BLUE, "weekend": ORANGE}
SEQUENTIAL = [
    [0.0, "#cce3fd"],
    [0.25, "#84b9f3"],
    [0.5, "#338ced"],
    [0.75, "#1b64be"],
    [1.0, "#0e3d7e"],
]
DIVERGING = [
    [0.0, "#1757ac"],
    [0.25, "#84b9f3"],
    [0.5, "#efefef"],
    [0.75, "#f29b9b"],
    [1.0, "#c42f30"],
]
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'


def available_datasets() -> list[str]:
    return [name for name in DATASETS if (EXPORTS / name / "agg_system_summary.csv").exists()]


def current_dataset() -> str:
    return st.session_state.get("dataset") or available_datasets()[0]


def _snapshot(dataset: str) -> tuple:
    """The dataset's CSV files with their sizes and change times.

    Part of every cache key, so new or changed exports are picked up. Streamlit Community Cloud
    pulls a push into the running server and keeps its caches, so a cache keyed on the dataset
    name alone kept serving tables loaded from the old CSVs.
    """
    folder = EXPORTS / dataset
    files = sorted(folder.glob("*.csv"))
    return (str(folder), *((p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in files))


@st.cache_resource(show_spinner=False, max_entries=4)
def _connection(dataset: str, snapshot: tuple) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for path in sorted((EXPORTS / dataset).glob("*.csv")):
        with path.open() as handle:
            columns = handle.readline().strip().split(",")
        types = ", ".join(f"'{c}': 'VARCHAR'" for c in columns if c in TEXT_COLUMNS)
        options = f", types = {{{types}}}" if types else ""
        con.sql(
            f"create table {path.stem} as "
            f"select * from read_csv('{path.as_posix()}', header = true{options})"
        )
    return con


@st.cache_data(show_spinner=False, max_entries=500)
def _query(dataset: str, snapshot: tuple, sql: str) -> pd.DataFrame:
    return _connection(dataset, snapshot).cursor().sql(sql).df()


def query(dataset: str, sql: str) -> pd.DataFrame:
    """Run SQL on the exported marts of one dataset. Cached until the exports change."""
    return _query(dataset, _snapshot(dataset), sql)


def has_table(dataset: str, name: str) -> bool:
    """Whether the dataset's exports include this table, for panels that can do without it."""
    return (EXPORTS / dataset / f"{name}.csv").exists()


def limits(dataset: str) -> pd.Series:
    """The limits and collection dates from marts.dim_settings (set in dbt/dbt_project.yml)."""
    return query(dataset, "select * from dim_settings").iloc[0]


def preliminary_banner(dataset: str) -> None:
    """Say clearly, on every page, when the numbers come from a collection still under way."""
    settings = limits(dataset)
    until = pd.Timestamp(settings.data_until_at)
    last_day = pd.Timestamp(settings.collection_end_at) - pd.Timedelta(hours=6)
    if bool(settings.is_preliminary):
        st.info(
            f"**Preliminary.** Data up to {until:%B} {until.day}, {until:%Y, %H:%M}. Collection "
            f"runs until the end of service on {last_day:%B} {last_day.day}, {last_day.year}, "
            "and every number here will be recalculated then.",
            icon=":material/hourglass_top:",
        )


def pct(value: float | None, digits: int = 1) -> str:
    return "n/a" if value is None or pd.isna(value) else f"{100 * value:.{digits}f}%"


def minutes(seconds: float | None) -> str:
    return "n/a" if seconds is None or pd.isna(seconds) else f"{seconds / 60:.1f} min"


def style(fig: go.Figure, height: int = 360) -> go.Figure:
    """Quiet axes and grid, the system font, and room for the legend above the plot."""
    fig.update_layout(
        # Streamlit sets its own default template. Use a plain one, so the styling here decides.
        template="plotly_white",
        height=height,
        margin={"l": 8, "r": 8, "t": 40, "b": 8},
        paper_bgcolor="white",
        plot_bgcolor="white",
        font={"family": FONT, "color": INK, "size": 13},
        hoverlabel={"bgcolor": "white", "font": {"color": INK, "family": FONT}},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0, "title": None},
    )
    axes = {
        "automargin": True,
        "gridcolor": GRID,
        "linecolor": AXIS,
        "zeroline": False,
        "tickfont": {"color": INK_2},
        "title": {"font": {"color": INK_2}},
    }
    fig.update_xaxes(**axes)
    fig.update_yaxes(**axes)
    return fig


def show(fig: go.Figure) -> None:
    st.plotly_chart(fig, theme=None, config={"displaylogo": False})


def target_line(fig: go.Figure) -> None:
    fig.add_hline(
        y=HALIFAX_TARGET,
        line={"color": INK_2, "dash": "dash", "width": 1},
        annotation_text="85% target",
        annotation_position="top left",
        annotation_font_color=INK_2,
    )


def uptime_figure(hours: pd.DataFrame, height: int | None = None) -> go.Figure:
    """Dates down, hours across, darker where the collector was up for more of the hour."""
    grid = hours.pivot(index="local_date", columns="hour_of_day", values="up_share")
    grid = grid.sort_index().reindex(columns=range(24))
    labels = [f"{day:%a %b %d}" for day in grid.index]
    fig = go.Figure(
        go.Heatmap(
            z=grid.to_numpy(dtype=float),
            x=[f"{hour:02d}:00" for hour in range(24)],
            y=labels,
            colorscale=SEQUENTIAL,
            zmin=0,
            zmax=1,
            xgap=2,
            ygap=2,
            colorbar={"title": {"text": "Up"}, "tickformat": ".0%", "thickness": 12},
            hovertemplate="%{y}, %{x}<br>Collector up %{z:.0%} of the hour<extra></extra>",
        )
    )
    fig.update_yaxes(autorange="reversed", showgrid=False, dtick=1)
    fig.update_xaxes(showgrid=False, dtick=2)
    return style(fig, height or 70 + 24 * len(labels))


def footer() -> None:
    st.divider()
    st.caption(
        f"{ATTRIBUTION} Licence: [Open Government Licence, Halifax]({LICENCE_URL}).  \n"
        f"{DISCLAIMER}  \n"
        f"{WEATHER_ATTRIBUTION} Licence: [Environment and Climate Change Canada data licence]"
        f"({WEATHER_LICENCE_URL}).  \n"
        "Data: Halifax Transit GTFS and GTFS-realtime feeds from Halifax Open Data."
    )
