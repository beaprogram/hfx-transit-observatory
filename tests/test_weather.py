from datetime import date

import duckdb
import pytest

from hfx_transit import weather

HEADER = (
    '"Longitude (x)","Latitude (y)","Station Name","Climate ID","Date/Time","Year","Month","Day",'
    '"Data Quality","Max Temp (°C)","Max Temp Flag","Min Temp (°C)","Min Temp Flag",'
    '"Mean Temp (°C)","Mean Temp Flag","Total Rain (mm)","Total Rain Flag","Total Snow (cm)",'
    '"Total Snow Flag","Total Precip (mm)","Total Precip Flag","Snow on Grnd (cm)",'
    '"Snow on Grnd Flag"\n'
)


def _row(day: str, snow: str = "0.0", snow_flag: str = "", max_temp: str = "1.0") -> str:
    return (
        f'"-63.51","44.88","HALIFAX STANDFIELD INTL","8202251","{day}","2026","12","20","",'
        f'"{max_temp}","","-3.6","","-1.7","","0.0","","{snow}","{snow_flag}","{snow}","","",""\n'
    )


CSV = (
    "\ufeff"
    + HEADER
    + _row("2026-12-20", "16.8")
    + _row("2026-12-21", "0.0", "T")
    + _row("2026-12-22", "", "M")
    + _row("2026-12-31", "", "", max_temp="")
).encode()


def test_parse_keeps_the_needed_columns_as_published():
    frame = weather.parse(CSV)
    assert list(frame.columns) == list(weather.COLUMNS.values())
    assert frame.total_snow_cm.tolist() == ["16.8", "0.0", "", ""]
    assert frame.total_snow_flag.tolist() == ["", "T", "M", ""]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"<!DOCTYPE html><html><body>Search</body></html>", "web page"),
        (b'"Date/Time","Total Snow (cm)"\n"2026-12-20","1"\n', "missing"),
        (CSV.replace(b'"8202251"', b'"8202250"'), "Expected climate station 8202251"),
    ],
)
def test_parse_rejects_anything_but_the_daily_csv_for_the_airport(content, message):
    with pytest.raises(weather.WeatherDataError, match=message):
        weather.parse(content)


def test_years_run_from_the_start_of_collection_to_its_end_or_today(settings):
    assert weather.years_to_fetch(settings, today=date(2026, 12, 24)) == [2026]
    assert weather.years_to_fetch(settings, today=date(2027, 3, 1)) == [2026, 2027]


class _Response:
    def __init__(self, content: bytes) -> None:
        self.content = content

    def raise_for_status(self) -> None:
        pass


def test_fetch_writes_one_file_per_year_and_reports_the_last_day(settings, monkeypatch):
    calls = []

    def fake_get(url, headers, timeout):
        calls.append((url, headers["User-Agent"]))
        return _Response(CSV)

    monkeypatch.setattr(weather.requests, "get", fake_get)
    counts = weather.fetch_weather(settings, today=date(2026, 12, 24))
    assert counts == {2026: (3, "2026-12-22")}
    assert "stationID=50620&Year=2026" in calls[0][0]
    assert "python-requests" not in calls[0][1]
    path = settings.weather_dir / "climate_daily_8202251_2026.csv"
    assert path.read_bytes() == CSV
    assert not list(settings.weather_dir.glob("*.tmp"))


def test_a_bad_download_leaves_the_previous_file(settings, monkeypatch):
    settings.weather_dir.mkdir(parents=True)
    path = settings.weather_dir / "climate_daily_8202251_2026.csv"
    path.write_bytes(CSV)
    monkeypatch.setattr(weather.requests, "get", lambda *a, **k: _Response(b"<html></html>"))
    with pytest.raises(weather.WeatherDataError):
        weather.fetch_weather(settings, today=date(2026, 12, 24))
    assert path.read_bytes() == CSV


def test_load_creates_the_raw_table_even_without_files(tmp_path):
    con = duckdb.connect()
    con.execute("create schema raw")
    assert weather.load_weather(con, tmp_path / "none") == {"weather_daily": 0}
    columns = [row[0] for row in con.execute("describe raw.weather_daily").fetchall()]
    assert columns == list(weather.COLUMNS.values())

    (tmp_path / "w").mkdir()
    (tmp_path / "w" / "climate_daily_8202251_2026.csv").write_bytes(CSV)
    assert weather.load_weather(con, tmp_path / "w") == {"weather_daily": 4}
    rows = con.execute(
        "select weather_date, total_snow_cm from raw.weather_daily order by 1"
    ).fetchall()
    assert rows[0] == ("2026-12-20", "16.8")
