# Exports for Power BI

The dbt marts as CSV files, one file per table. The dashboard reads the same files.

| Folder | Source | Refresh with |
|---|---|---|
| `latest/` | The collected data in `data/warehouse.duckdb` | `make build`, then `make exports` |
| `sample/` | The small sample in `data/sample.duckdb` (December 17, 2026, five routes) | `make build-sample`, then `make exports-sample` |

The stop-level fact table (`fct_stop_events`, one row per trip, stop and day) is not exported because it is too large for CSV. Query it in DuckDB instead.

## Loading into Power BI

1. Get data, Text/CSV, and load every file in one folder.
2. In Power Query, set every column ending in `_id` to Text. Some route and stop ids look like numbers, but `10A` and `9B` are ids too.
3. Columns that start with `otp_` or `data_coverage`, or end in `_share`, are shares from 0 to 1. Format them as percentages.
4. Times are Halifax local time.

## Tables

| File | One row per | Joins on |
|---|---|---|
| `dim_dates.csv` | Service date | `service_date` |
| `dim_routes.csv` | Bus route | `route_id` |
| `dim_stops.csv` | Stop, with coordinates | `stop_id` |
| `agg_system_summary.csv` | The whole system, whole period (one row) | |
| `agg_system_daily.csv` | Service date | `service_date` |
| `agg_route_reliability.csv` | Route, whole period, with its rank | `route_id` |
| `agg_route_daily.csv` | Route and service date | `route_id`, `service_date` |
| `agg_route_hour.csv` | Route, weekday or weekend, scheduled hour | `route_id` |
| `agg_route_headway.csv` | Route and service date, frequent routes only | `route_id`, `service_date` |
| `agg_route_stop_reliability.csv` | Route, direction and stop | `route_id`, `stop_id` |
| `agg_stop_reliability.csv` | Stop, with its rank | `stop_id` |
| `agg_segment_reliability.csv` | Route, direction and pair of consecutive stops, with its rank | `route_id`, `from_stop_id` and `to_stop_id` to `stop_id` |
| `agg_collection_hours.csv` | Clock hour of the collection period | |
| `agg_usable_hours_by_day.csv` | Calendar date | |
| `agg_usable_hours_by_hour_of_day.csv` | Hour of the day | |
| `fct_collector_gaps.csv` | Break in collection, per feed | |
| `dim_settings.csv` | The limits used for rankings, and the collection dates (one row) | |
| `dim_weather_day.csv` | Service date, with the weather at Halifax Stanfield airport | `service_date` |
| `agg_snow_day_comparison.csv` | On-time performance on snow days against other days (one row) | |

Relate the dimension tables one to many on the columns above. Metric definitions are in the main README.

## Rankings and thin samples

`otp_rank`, `reliability_rank` and `delay_rank` are filled only for routes, stops and segments with enough data. The limits are in `dim_settings.csv`: `min_timepoint_arrivals` for a route, `min_stop_departures` for a stop, and `min_segment_trips` for a segment, which also needs a route with enough data. `is_thin_sample` marks everything with less. Rank on these columns rather than sorting the raw values, so a route seen on a few trips cannot lead a ranking.

In `agg_snow_day_comparison.csv`, report a snow effect only when `is_clear_difference` is true. `is_thin_sample` is true while there are fewer snow days than `min_snow_days` in `dim_settings.csv`.

`delay_rank` takes at most `max_segments_per_route` segments from each route, so one route cannot fill the list; `route_segment_rank` ranks every segment with enough data within its route. For the full list, filter `is_thin_sample` to false and sort by `median_added_seconds`. `is_preliminary` in `dim_settings.csv` is true while collection is still running.

## Attribution

Contains information licenced under the Open Government Licence—Halifax. Licence: [Open Government Licence, Halifax](https://data-hrm.hub.arcgis.com/pages/open-data-licence)

This project is independent and is not endorsed by Halifax Regional Municipality or Halifax Transit.

Weather: based on Environment and Climate Change Canada data. Licence: [Environment and Climate Change Canada data licence](https://climate.weather.gc.ca/prods_servs/attachment1_e.html). The weather data is redistributed under the Environment and Climate Change Canada data licence, free of charge. Anyone who uses it from this project accepts the same licence terms.
