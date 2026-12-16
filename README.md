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

## Data limitations

- Observed times are the realtime feed's own estimates, not a separate measurement from each bus.
- Coverage is below 100%. Network outages, feed outages and collector restarts all create gaps.
- The collection window includes the December holidays. December 20 to January 4 is tagged so it can be compared with normal service.

## ATTRIBUTION

> **Pending confirmation.** The exact licence wording for Halifax open data will be placed here once it has been verified against the [Halifax Open Data Licence](https://data-hrm.hub.arcgis.com/pages/open-data-licence).

This is an independent project. It is not affiliated with or endorsed by Halifax Transit or Halifax Regional Municipality.
