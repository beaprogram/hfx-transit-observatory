# HFX Transit Reliability Observatory

[![CI](https://github.com/beaprogram/hfx-transit-observatory/actions/workflows/ci.yml/badge.svg)](https://github.com/beaprogram/hfx-transit-observatory/actions/workflows/ci.yml)

**Measures how reliable Halifax Transit buses really are, and shows which routes, stops and stretches of road need attention first.**

<!-- status:start -->
> **Preliminary.** Based on data up to December 24, 2026, 09:01. Collection runs until the end of service on January 30, 2027, and every number here will be recalculated when it ends. The findings, the memo and the dashboard are recalculated from the data with `make refresh`.
<!-- status:end -->

## Dashboard

**Live dashboard: https://hfx-transit-observatory.streamlit.app**

It has four pages: an overview, stops and road segments on a map, a drill-down for each route, and data coverage. It also runs locally with `make dashboard` (see [How to run](#how-to-run)).

[![The dashboard overview page: headline numbers, the route leaderboard and the route by hour map](docs/images/dashboard.png)](https://hfx-transit-observatory.streamlit.app)

## Key findings

<!-- findings:start -->
| Measure | On time | Source |
|---|---|---|
| Halifax Transit target, conventional bus | 85% | [2025/26 Q1 performance report](https://cdn.halifax.ca/media/92630) |
| Halifax Transit published result, April to June 2025 | 72% | [2025/26 Q1 performance report](https://cdn.halifax.ca/media/92630) |
| This project, December 15 to December 24, 2026 (preliminary) | 62.7% | `marts.agg_system_summary` |

The time periods differ, so a gap between them is not proof of a change in service.

- **62.7% of timepoint arrivals were on time** by Halifax Transit's own standard, 22.3 points below its 85% target.
- **The 10 least reliable routes cause 41.7% of all minutes late** while carrying 25.6% of observed stop events. The least reliable is 72 Portland Hills, at 49.4% on time.
- **36.9% of arrivals at the last stop were more than a minute early**, a sign of spare time in the schedule. Without last stops, on-time performance would be 69.3%. The most padded route with enough data is 84 Glendale Express.

**Snow days:** No clear snow effect yet: only 1 day had at least 2 cm of snowfall at Halifax Stanfield airport, fewer than the 3 needed for a fair comparison (on that day 75.9% of timepoint arrivals were on time, against 62.5% on other days).

The recommendations that follow from these are in [docs/memo.md](docs/memo.md).
<!-- findings:end -->

The headline metric uses Halifax Transit's own definition. Terminals are timepoints, so the last stop of each trip counts, and the numbers can be read side by side.

## Architecture

```mermaid
flowchart LR
    feeds["Halifax Transit GTFS-realtime<br/>trip updates, positions, alerts"] --> collector["Collector on a Mac<br/>launchd, every 30 seconds"]
    schedule["GTFS schedule"] --> collector
    weather["Environment Canada<br/>daily weather, make weather"] --> parquet
    collector --> parquet[("Parquet files on an external SSD<br/>partitioned by date")]
    parquet --> load["make load<br/>DuckDB raw tables"]
    load --> dbt["dbt: staging, intermediate, marts<br/>with data and unit tests"]
    dbt --> notebook["Analysis notebook"]
    dbt --> report["make report<br/>README findings and memo"]
    dbt --> exports["CSV exports"]
    exports --> dashboard["Streamlit dashboard"]
    exports --> powerbi["Power BI"]
```

The collector runs on the author's laptop, so coverage follows the times the laptop was at home, and buses due during a collector gap are left out so the gaps do not bias on-time results.

### Usable hours

Every result is calculated only from the time the collector was running. This table shows which hours of the day that time covers, so it is clear which hours the results speak for.

<!-- usable-hours:start -->
_Data up to December 24, 2026, 09:01, updated with `make report`. An hour is usable when the collector was up for at least 90% of it. Hours with fewer than 200 timepoint arrivals are marked thin: results for them are shown, but are uncertain._

**68 of 204 collected hours were usable (33.3%).** Raw coverage is 28.5% of scheduled stop events. Without the ones due during a collector gap, it is 87.0%.

| Hour | Usable days | On weekdays | On weekend days | Coverage | Without gaps | Timepoint arrivals |
|---|---|---|---|---|---|---|
| 00:00 | 2 of 9 | 29% | 0% | 29.2% | 93.1% | 823 |
| 01:00 | 2 of 9 | 29% | 0% | 25.0% | 96.8% | 121 (thin) |
| 02:00 | 3 of 9 | 43% | 0% | 14.3% | 100.0% | 2 (thin) |
| 03:00 | 6 of 9 | 57% | 100% | n/a | n/a | 0 (thin) |
| 04:00 | 5 of 9 | 43% | 100% | 30.0% | 50.0% | 6 (thin) |
| 05:00 | 5 of 9 | 43% | 100% | 41.8% | 91.9% | 626 |
| 06:00 | 4 of 9 | 43% | 50% | 41.4% | 91.9% | 3,434 |
| 07:00 | 4 of 9 | 43% | 50% | 36.9% | 91.6% | 4,157 |
| 08:00 | 2 of 9 | 29% | 0% | 23.4% | 93.8% | 2,557 |
| 09:00 | 2 of 9 | 29% | 0% | 25.0% | 91.9% | 1,901 |
| 10:00 | 2 of 8 | 33% | 0% | 24.3% | 92.2% | 1,576 |
| 11:00 | 2 of 8 | 33% | 0% | 24.8% | 94.7% | 1,560 |
| 12:00 | 2 of 8 | 33% | 0% | 27.1% | 93.4% | 1,681 |
| 13:00 | 2 of 8 | 33% | 0% | 31.4% | 93.7% | 2,000 |
| 14:00 | 3 of 8 | 50% | 0% | 35.0% | 93.2% | 2,329 |
| 15:00 | 2 of 8 | 33% | 0% | 33.7% | 92.8% | 2,774 |
| 16:00 | 3 of 8 | 50% | 0% | 37.7% | 89.5% | 3,759 |
| 17:00 | 1 of 8 | 17% | 0% | 16.3% | 83.5% | 1,694 |
| 18:00 | 1 of 8 | 17% | 0% | 11.5% | 77.5% | 1,047 |
| 19:00 | 1 of 8 | 17% | 0% | 19.2% | 86.4% | 1,140 |
| 20:00 | 2 of 8 | 33% | 0% | 23.3% | 70.9% | 1,261 |
| 21:00 | 4 of 8 | 67% | 0% | 35.6% | 69.0% | 1,844 |
| 22:00 | 4 of 9 | 57% | 0% | 37.6% | 71.9% | 1,899 |
| 23:00 | 4 of 9 | 57% | 0% | 32.3% | 72.9% | 1,365 |

<details>
<summary>Usable hours per day</summary>

| Date | Day | Collector up | Usable hours | Coverage | Without gaps |
|---|---|---|---|---|---|
| Dec 15 | Tuesday | 1.7 of 1.7 h | 1 | 85.7% | 93.7% |
| Dec 16 | Wednesday | 5.7 of 24.0 h | 5 | 11.6% | 88.4% |
| Dec 17 | Thursday | 21.4 of 24.0 h | 21 | 88.5% | 90.4% |
| Dec 18 | Friday | 18.0 of 24.0 h | 18 | 57.2% | 93.5% |
| Dec 19 | Saturday | 3.8 of 24.0 h | 3 | 1.7% | 92.6% |
| Dec 20 | Sunday | 5.4 of 24.0 h | 5 | 7.4% | 91.8% |
| Dec 21 | Monday | 13.4 of 24.0 h | 12 | 43.1% | 91.0% |
| Dec 22 | Tuesday | 5.4 of 24.0 h | 3 | 6.2% | 33.2% |
| Dec 23 | Wednesday | 0.0 of 24.0 h | 0 | 0.0% | n/a |
| Dec 24 | Thursday | 0.0 of 9.0 h | 0 | 0.0% | n/a |

</details>
<!-- usable-hours:end -->

### Data model

`make load` creates the raw tables, and dbt turns them into tested models.

| Table in `marts` | One row per |
|---|---|
| `fct_stop_events` | Trip, stop and service date, with scheduled and observed times, delay, and a reason when there is no observation |
| `agg_route_daily` | Route and service date |
| `agg_route_hour` | Route, hour, and weekday or weekend |
| `agg_route_headway` | Route and service date, for buses due every 15 minutes or less |
| `agg_route_reliability` | Route over the whole period, with its share of lateness and its rank |
| `agg_stop_reliability` | Stop, ranked by typical delay and by how much it varies |
| `agg_segment_reliability` | Route, direction and pair of consecutive stops, ranked by the delay added between them, at most a set number per route |
| `agg_route_stop_reliability` | Route, direction and stop, for delay along a route |
| `agg_system_summary`, `agg_system_daily` | The whole system, overall and per service date |
| `fct_collector_gaps` | Logged break in collection, with its reason |
| `agg_collection_hours` | Local clock hour, with how long the collector was up and the coverage of buses due in it |
| `agg_usable_hours_by_day`, `agg_usable_hours_by_hour_of_day` | Calendar date, and hour of the day |
| `dim_dates`, `dim_routes`, `dim_stops` | Service date, route, stop |
| `dim_settings` | One row: the limits used for rankings, the collection end and whether the results are still preliminary |
| `dim_weather_day` | Service date, with snowfall, precipitation, snow on the ground and temperatures at Halifax Stanfield airport |
| `agg_snow_day_comparison` | One row: on-time performance and median delay on snow days against other days, with a 95% interval |

The fact table starts from the schedule, so missing data stays visible. `dim_dates.is_complete_day` marks the days that can be compared with each other.

Four properties of the feed would give wrong results if they were ignored:

| What the feed does | What the models do |
|---|---|
| Trips without an assigned bus repeat the schedule, so they look perfectly on time | Do not count them as observed |
| Stops are renumbered when a detour adds temporary stops | Match on the stop id, not the stop number |
| A few stops are revised long after the bus has passed | Ignore revisions that appear more than 30 minutes later |
| A bus is sometimes assigned to the wrong trip | Exclude implausible delays and count them |

## Metric definitions

| Metric | Definition |
|---|---|
| On-time (headline) | Arrival between 1 minute early and 3 minutes late, at timepoints. This is [Halifax Transit's standard](https://cdn.halifax.ca/media/91554) for conventional buses. |
| Headline without last stops | The headline metric, leaving out the last stop of each trip. It shows how much arrivals at the end of the line affect the result. |
| Early at the last stop | Share of arrivals at the last stop of a trip that are more than 1 minute early. A high share points to spare time in the schedule (padding). |
| On-time (secondary) | Departure between 1 minute early and 5 minutes late, at all stops. |
| On-time performance (OTP) | On-time stop events divided by total observed stop events. |
| Observed stop event | A bus was assigned, and the feed's last estimate for the stop was made no more than 60 seconds before departure, or after it. Delays of more than 10 minutes early or 2 hours late are treated as bad data and counted separately. |
| Data coverage | Observed stop events divided by scheduled stop events. Collector gaps are logged with a reason, so missing data can be explained. |
| Coverage without gaps | The same, leaving out stop events that were due while the collector was down. It shows how complete the data is for the time the collector was running. |
| Usable hour | A clock hour in which the collector was up for at least 90% of the time. |
| Enough data | Enough observations to rank: timepoint arrivals for a route or hour, observed departures for a stop, observed trips for a segment between two stops on a route that has enough data. The limits are listed below the table. Rankings (worst routes, stops and segments, and each route's share of lateness) include only these. Routes with less are listed separately as "not enough data yet". |
| Segment ranking | Segments with enough data, ordered by the median delay added between the two stops, with at most a set number per route so that one route cannot fill the list. The full list is the "All segments" table in the notebook and the dashboard. |
| Thin sample | A result with less than enough data. It is shown, but marked "(thin)", because it can change a lot with more data. |
| Headway adherence | Share of actual gaps between buses that are within 50% of the scheduled gap, on routes scheduled every 15 minutes or better. |
| Snow day | A service date with at least a set amount of snowfall at Halifax Stanfield airport (limit below). Snow days are compared with other days on the headline metric, with a 95% interval from resampling whole trips. With fewer snow days than the minimum below, the comparison is marked thin and never reported as an effect. |

<!-- limits:start -->
Current limits: a route or an hour needs 200 timepoint arrivals, a stop 200 observed departures and a segment 50 observed trips. The segment ranking shows at most 3 segments per route. An hour is usable when the collector was up for 90% of it. A snow day has at least 2 cm of snowfall, and the snow day comparison needs 3 snow days. `make limits-report` shows how many routes, stops and segments each limit ranks.
<!-- limits:end -->

All limits and thresholds are set in one place, the `vars` in `dbt/dbt_project.yml`, and copied into `marts.dim_settings` for the notebook, the dashboard and the report. Cancelled trips are reported separately and do not count in OTP. The two ferry routes are excluded. Trips that run past midnight stay on the service date they started on.

## How to run

Requires macOS or Linux, [uv](https://docs.astral.sh/uv/) and make. The launchd targets are for macOS only. Run everything from the repository root.

**Try it with the included sample (no waiting):**

```bash
make setup
make build-sample
```

This loads five routes for the full service day of December 17, 2026 into `data/sample.duckdb`. It then builds and tests every model.

**Use your own collected data:** `make weather` downloads the daily weather from Environment Canada, then `make build` does the same in `data/warehouse.duckdb`. It can be rerun at any time, also while the collector is running. Close other programs that have the database open first.

**Model documentation:** `make docs` writes a single page to `dbt/target/static_index.html`.

**Analysis:** `make notebook` reruns `notebooks/analysis.ipynb` on the warehouse and saves the results in it. Every number in its text is calculated when it runs. `make notebook-sample` checks that it also runs on the sample. `make report` rewrites the status, key findings, limits and usable hours in this README, and the memo in [docs/memo.md](docs/memo.md), from the warehouse. `make refresh` runs `build`, `exports`, `notebook` and `report` in that order, so one command brings every number up to date.

**Dashboard:** `make dashboard` opens it at http://localhost:8501. It has four pages: an overview with headline numbers, the route leaderboard and a route by hour map; stops and road segments on a map; a drill-down for each route; and data coverage, which shows when the data was collected. It reads only the CSV exports in `exports/`, so it also runs without the collected data. A switch in the sidebar chooses the latest snapshot or the sample. `make dashboard-test` runs every page headless on both.

**Power BI:** `make exports` writes every mart to `exports/latest/*.csv`. See [exports/README.md](exports/README.md) for how to load and relate the tables.

**Checks:** `make lint`, `make test`, `make dashboard-test` and `make check-dashes` run locally. GitHub Actions runs all of them, plus `make build-sample`, on every push and pull request ([.github/workflows/ci.yml](.github/workflows/ci.yml)).

**After collection ends:** see [docs/after-collection.md](docs/after-collection.md).

Run `make help` for every target.

### Publishing the dashboard

The dashboard runs on Streamlit Community Cloud at https://hfx-transit-observatory.streamlit.app, from `main`, using the committed exports, with the main file `dashboard/app.py` and Python 3.12. It redeploys by itself after every push. It installs `dashboard/requirements.txt`; regenerate that file with `make dashboard-requirements` after changing `dashboard/pyproject.toml`. To publish newer data, run `make refresh`, then commit `exports/latest`, `README.md`, `docs/memo.md` and the notebook.

### Collecting realtime data

The collector polls trip updates and vehicle positions every 30 seconds and service alerts every 2 minutes. It stores only what changed, in Parquet files partitioned by date. It stops by itself at 04:00 on January 31, 2027, after the last January 30 trips have finished.

| Task | Command |
|---|---|
| Start | `make collector-start` |
| Check health, stored data and gaps | `make collector-status` |
| Follow the log | `make collector-logs` |
| Stop and save | `make collector-stop` |
| Fallback without launchd | `make collector-nohup-start` and `make collector-nohup-stop` |

The log is `logs/collector.log`. The plain nohup command, if make is not available, is:

```bash
nohup .venv/bin/python -m hfx_transit collect > /dev/null 2>> logs/collector.stderr.log &
```

**First start:** macOS asks whether python3.12 may access files on a removable volume. Choose Allow, or nothing is collected. The setting is under System Settings, Privacy & Security, Files and Folders. macOS may ask again after a Python upgrade.

**Sleep:** the collector prevents idle sleep. Closing the lid still puts a Mac to sleep, which creates a gap.

### Restarting after a reboot or SSD reconnect

| What happened | What to do |
|---|---|
| The Mac restarted or you logged out | Log in with the SSD connected. Collection resumes by itself. |
| The SSD was disconnected while the Mac stayed on | Reconnect it. Collection resumes by itself, within about a minute. |
| The Mac was shut down | Nothing is collected until it is on and you have logged in. |
| The same, but using the nohup fallback | Reconnect it, then run `make collector-nohup-start`. |
| You want to unplug the SSD | Run `make collector-stop` first. This saves the last few minutes of data. |

Then run `make collector-status`. It should say `loaded, running`, `Autostart on` and `RUNNING`.

`make collector-start` installs one small file outside the project, `~/Library/LaunchAgents/com.beaprogram.hfx-transit-collector.plist`. It starts the collector at login and whenever a drive is connected. Code, data and logs stay on the SSD. `make collector-stop` removes the file, so a stopped collector stays off, also after a restart. Run it once after January 31 to clean up.

If the SSD disappears during a run, the collector exits without leaving partial files. The log is on the missing drive, so the reason goes to the macOS system log and to a small marker file, `/tmp/hfx-transit-collector-exit.json`. The next start uses that marker to explain the gap. Up to 5 minutes of unsaved data can be lost.

### The gaps table

Every break longer than 90 seconds (6 minutes for alerts) is a row in `raw.collector_gaps` with the feed, start, end, duration and reason.

| Reason | Meaning |
|---|---|
| `stopped_by_user`, `collection_finished` | Planned stop |
| `system_shutdown` | The Mac was shut down or restarted, and the collector saved its data first |
| `terminated` | macOS stopped the collector without a restart, for example at logout |
| `ssd_disconnected`, `disk_write_error` | Storage problem |
| `mac_asleep`, `mac_restarted` | The Mac was asleep, or went off without a clean shutdown |
| `dns_error`, `connection_error`, `timeout`, `request_error` | Network problem |
| `http_503` and similar | The feed server returned an error |
| `feed_not_updating`, `empty_feed`, `empty_response`, `invalid_feed` | The feed was reachable but had no usable new data. `empty_feed` is normal for bus positions at night. |
| `collector_crashed`, `unclean_exit`, `collector_stalled`, `processing_error` | Collector problem, see the log |

## Data limitations

- Observed times are the realtime feed's own estimates, not a separate measurement from each bus.
- Coverage is below 100%. The collector only runs while the laptop is at home, and network outages, feed outages and restarts also create gaps. Hours of the day that were rarely collected are less well represented, see Usable hours.
- Buses due during a collector gap are never counted, even if they were seen afterwards. Only the late ones would be seen, which would bias the result.
- Some buses appear to be assigned to the wrong trip. In the first test, one bus ran two trips almost exactly one hour before their scheduled time.
- The feed almost always gives the same time for arrival and departure, so time spent waiting at a stop is not visible.
- The collection window includes the December holidays. December 20 to January 4 is tagged so it can be compared with normal service.
- Weather comes from one station, Halifax Stanfield airport, about 30 km from downtown, so a snow day there may not match the city exactly. Snow days are compared with all other days, so a snow day that falls on a weekend or holiday also differs in its schedule. Trips on the same day share the same weather, so the trip-level interval is too narrow with few snow days: below the minimum number of snow days the result is marked thin.

## Tech stack

| Part | Tools |
|---|---|
| Collection | Python 3.12, gtfs-realtime-bindings, requests, pyarrow, launchd, Environment Canada climate data |
| Storage and models | Parquet, DuckDB, dbt-core with dbt-duckdb |
| Analysis | Jupyter, pandas, NumPy, matplotlib |
| Dashboard and BI | Streamlit, Plotly, CSV exports for Power BI |
| Quality | pytest, dbt data and unit tests, Streamlit AppTest, ruff, uv lock files, GitHub Actions |

## ATTRIBUTION

Contains information licenced under the Open Government Licence—Halifax.

Licence: [Open Government Licence, Halifax](https://data-hrm.hub.arcgis.com/pages/open-data-licence)

This project is independent and is not endorsed by Halifax Regional Municipality or Halifax Transit.

Weather: based on Environment and Climate Change Canada data. Licence: [Environment and Climate Change Canada data licence](https://climate.weather.gc.ca/prods_servs/attachment1_e.html). The weather data is redistributed under the Environment and Climate Change Canada data licence, free of charge. Anyone who uses it from this project accepts the same licence terms.
