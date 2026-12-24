"""Daily weather at Halifax Stanfield International Airport, from Environment Canada.

`make weather` downloads the daily climate data for every year of the collection period into
<data dir>/weather, one CSV per year, exactly as published. `make load` reads those files into
raw.weather_daily. Values stay text there, as published; dbt sets the types.

Data: based on Environment and Climate Change Canada data, under the ECCC data licence
(https://climate.weather.gc.ca/prods_servs/attachment1_e.html).
"""

from __future__ import annotations

import io
import logging
from datetime import date, datetime
from pathlib import Path

import duckdb
import pandas as pd
import requests

from .config import LOCAL_TZ, Settings
from .guard import StorageGuard

log = logging.getLogger(__name__)

STATION_ID = 50620  # HALIFAX STANFIELD INT'L A, daily data since 2012
CLIMATE_ID = "8202251"
BULK_URL = (
    "https://climate.weather.gc.ca/climate_data/bulk_data_e.html?format=csv"
    "&stationID={station}&Year={year}&Month=1&Day=1&timeframe=2&submit=Download+Data"
)
FIRST_YEAR = 2026  # collection started on December 15, 2026
# The server returns a web page instead of the CSV to the default python-requests user agent.
HEADERS = {"User-Agent": "hfx-transit-observatory weather loader"}

# Published column name -> raw column name. Only these are kept.
COLUMNS = {
    "Climate ID": "climate_id",
    "Station Name": "station_name",
    "Date/Time": "weather_date",
    "Data Quality": "data_quality",
    "Max Temp (°C)": "max_temp_c",
    "Max Temp Flag": "max_temp_flag",
    "Min Temp (°C)": "min_temp_c",
    "Min Temp Flag": "min_temp_flag",
    "Total Snow (cm)": "total_snow_cm",
    "Total Snow Flag": "total_snow_flag",
    "Total Precip (mm)": "total_precip_mm",
    "Total Precip Flag": "total_precip_flag",
    "Snow on Grnd (cm)": "snow_on_ground_cm",
    "Snow on Grnd Flag": "snow_on_ground_flag",
}


class WeatherDataError(RuntimeError):
    """The download was not the expected daily climate CSV."""


def file_name(year: int) -> str:
    return f"climate_daily_{CLIMATE_ID}_{year}.csv"


def parse(content: bytes) -> pd.DataFrame:
    """Read one published CSV and keep the columns above, as text. Checks it is the right file."""
    if content.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
        raise WeatherDataError("Environment Canada returned a web page instead of the CSV")
    try:
        frame = pd.read_csv(
            io.BytesIO(content), dtype=str, keep_default_na=False, encoding="utf-8-sig"
        )
    except (pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise WeatherDataError(f"Not a climate data CSV: {exc}") from exc
    missing = [column for column in COLUMNS if column not in frame.columns]
    if missing:
        raise WeatherDataError(f"Not a daily climate data CSV, missing {', '.join(missing)}")
    stations = set(frame["Climate ID"]) - {""}
    if stations != {CLIMATE_ID}:
        raise WeatherDataError(f"Expected climate station {CLIMATE_ID}, got {sorted(stations)}")
    return frame[list(COLUMNS)].rename(columns=COLUMNS)


def years_to_fetch(settings: Settings, today: date | None = None) -> list[int]:
    """Every year from the start of collection to the end of collection or today, if earlier."""
    today = today or datetime.now(LOCAL_TZ).date()
    last = min(today, settings.collect_until.date())
    return list(range(FIRST_YEAR, last.year + 1))


def fetch_weather(settings: Settings, today: date | None = None) -> dict[int, tuple[int, str]]:
    """Download the daily climate CSV for each year.

    Returns, per year, the number of days with data and the last of them. Environment Canada
    publishes a day's values a day or two later, and the file lists future days without values.
    """
    guard = StorageGuard(settings.data_dir)
    folder = settings.weather_dir
    counts = {}
    for year in years_to_fetch(settings, today):
        url = BULK_URL.format(station=STATION_ID, year=year)
        response = requests.get(url, headers=HEADERS, timeout=settings.request_timeout_seconds * 4)
        response.raise_for_status()
        frame = parse(response.content)
        guard.check()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / file_name(year)
        temp = path.with_name(path.name + ".tmp")
        try:
            temp.write_bytes(response.content)
            temp.replace(path)
        except OSError as exc:
            temp.unlink(missing_ok=True)
            raise guard.failure(f"Writing {path.name}", exc) from exc
        with_data = frame[(frame.total_snow_cm != "") | (frame.max_temp_c != "")]
        counts[year] = (len(with_data), with_data.weather_date.max() if len(with_data) else "")
        log.info("Saved %s", path)
    return counts


def load_weather(con: duckdb.DuckDBPyConnection, weather_dir: Path) -> dict[str, int]:
    """Rebuild raw.weather_daily from every downloaded year. Empty if nothing was downloaded."""
    paths = sorted(weather_dir.glob(f"climate_daily_{CLIMATE_ID}_*.csv"))
    if paths:
        frame = pd.concat([parse(path.read_bytes()) for path in paths], ignore_index=True)
    else:
        frame = pd.DataFrame({column: pd.Series(dtype=str) for column in COLUMNS.values()})
    frame = frame.drop_duplicates("weather_date", keep="last")
    con.register("incoming_weather", frame)
    try:
        con.execute("create or replace table raw.weather_daily as select * from incoming_weather")
    finally:
        con.unregister("incoming_weather")
    return {"weather_daily": len(frame)}
