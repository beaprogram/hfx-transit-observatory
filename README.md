# HFX Transit Reliability Observatory

**Measures how reliable Halifax Transit buses really are, and shows which routes, stops and hours need attention first.**

> Status: data collection runs from December 15, 2026 to January 15, 2027. Findings and the dashboard link are added as each phase is finished. No results are quoted here until they come from the collected data.

## How this compares with Halifax Transit's own reporting

| Measure | Value | Source |
|---|---|---|
| Halifax Transit target, conventional bus | 85% on time | [2025/26 Q1 performance report](https://cdn.halifax.ca/media/92630) |
| Halifax Transit published result, April to June 2025 | 72% on time | [2025/26 Q1 performance report](https://cdn.halifax.ca/media/92630) |
| This project | Published after the first full analysis | `fct_stop_events` |

The headline metric uses Halifax Transit's own definition, so these numbers can be read side by side. The time periods differ, so a gap between them is not proof of a change in service.

## Metric definitions

| Metric | Definition |
|---|---|
| On-time (headline) | Arrival between 1 minute early and 3 minutes late, at timepoints. This is [Halifax Transit's standard](https://cdn.halifax.ca/media/91554) for conventional buses. |
| On-time (secondary) | Departure between 1 minute early and 5 minutes late, at all stops. |
| On-time performance (OTP) | On-time stop events divided by total observed stop events. |
| Observed stop event | The feed's last estimate for the stop was made no more than 60 seconds before departure, or after it. |
| Data coverage | Observed stop events divided by scheduled stop events. Collector gaps are logged with a reason, so missing data can be explained. |
| Headway adherence | Share of actual gaps between buses that are within 50% of the scheduled gap, on routes scheduled every 15 minutes or better. |

Thresholds are configurable. Cancelled trips are reported separately and do not count in OTP. The two ferry routes are excluded. Trips that run past midnight stay on the service date they started on.

## How to run

Requires macOS or Linux, [uv](https://docs.astral.sh/uv/) and make. The launchd targets are for macOS only. Run everything from the repository root.

**Try it with the included sample (no waiting):**

```bash
make setup
make load-sample
```

This loads five routes and a short evening window, collected on December 15, 2026, into `data/sample.duckdb`.

**Load your own collected data:** `make load` rebuilds the raw tables in `data/warehouse.duckdb`. It can be rerun at any time, also while the collector is running.

Run `make help` for every target.

### Collecting realtime data

The collector polls trip updates and vehicle positions every 30 seconds and service alerts every 2 minutes. It stores only what changed, in Parquet files partitioned by date. It stops by itself at 04:00 on January 16, 2027, after the last January 15 trips have finished.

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
| The Mac restarted or you logged out | Connect the SSD, then run `make collector-start`. The job is not installed in the home folder, so it does not start by itself. |
| The SSD was disconnected while the Mac stayed on | Reconnect it. launchd retries every minute and collection resumes by itself. |
| The same, but using the nohup fallback | Reconnect it, then run `make collector-nohup-start`. |
| You want to unplug the SSD | Run `make collector-stop` first. This saves the last few minutes of data. |

Then run `make collector-status`. The first lines should say `loaded, running` and `RUNNING`.

If the SSD disappears during a run, the collector exits without leaving partial files. The log is on the missing drive, so the reason goes to the macOS system log and to a small marker file, `/tmp/hfx-transit-collector-exit.json`. The next start uses that marker to explain the gap. Up to 5 minutes of unsaved data can be lost.

### The gaps table

Every break longer than 90 seconds (6 minutes for alerts) is a row in `raw.collector_gaps` with the feed, start, end, duration and reason.

| Reason | Meaning |
|---|---|
| `stopped_by_user`, `collection_finished` | Planned stop |
| `ssd_disconnected`, `disk_write_error` | Storage problem |
| `mac_asleep`, `mac_restarted` | The computer was off or asleep |
| `dns_error`, `connection_error`, `timeout`, `request_error` | Network problem |
| `http_503` and similar | The feed server returned an error |
| `feed_not_updating`, `empty_feed`, `empty_response`, `invalid_feed` | The feed was reachable but had no usable new data |
| `collector_crashed`, `unclean_exit`, `collector_stalled`, `processing_error` | Collector problem, see the log |

## Data limitations

- Observed times are the realtime feed's own estimates, not a separate measurement from each bus.
- Coverage is below 100%. Network outages, feed outages and collector restarts all create gaps.
- Some buses appear to be assigned to the wrong trip. In the first test, one bus ran two trips almost exactly one hour before their scheduled time.
- The collection window includes the December holidays. December 20 to January 4 is tagged so it can be compared with normal service.

## ATTRIBUTION

> **Pending confirmation.** The exact licence wording for Halifax open data will be placed here once it has been verified against the [Halifax Open Data Licence](https://data-hrm.hub.arcgis.com/pages/open-data-licence).

This is an independent project. It is not affiliated with or endorsed by Halifax Transit or Halifax Regional Municipality.
