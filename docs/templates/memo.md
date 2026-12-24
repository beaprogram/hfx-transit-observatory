<!-- Template for docs/memo.md. Every $name is filled in from the marts by `make report`. Edit the wording here, never in docs/memo.md. -->
# Where to start improving bus reliability$title_suffix

**To:** Halifax Transit Operations
**From:** HFX Transit Reliability Observatory, an independent analysis of Halifax Transit's open data
**Data:** $period

$status_note

## Summary

Measured by Halifax Transit's own standard, **$otp of timepoint arrivals were on time**, $gap_to_target points below the $target target. The published result for April to June 2025 was $published; the periods differ, so the comparison shows scale, not a trend. The shortfall is concentrated in a few routes, in spare time at the end of the line, and on a few stretches of road, which makes it practical to act on.

## Recommendations

1. **Review running times on the least reliable routes first.** $routes_text

2. **Move spare time from the end of the line to where delay builds.** $padding_text

3. **$peak_title** $peak_text

4. **Target the stretches of road where buses lose time.** $segments_text

$snow_text

## How to read these numbers

- On time means arriving between 1 minute early and 3 minutes late at a timepoint, Halifax Transit's standard for conventional buses. Terminals are timepoints, so the last stop of each trip counts.
- The data was collected on a laptop, so it covers $usable_hours of $collected_hours hours. Buses due while the collector was down are left out rather than counted as missing or late. $coverage_text
- Rankings include only routes with at least $min_route timepoint arrivals, stops with at least $min_stop observed departures and road segments with at least $min_segment observed trips, at most $max_per_route per route. $not_enough_text
- Observed times are the realtime feed's own estimates, not a separate measurement.
- A snow day has at least $snow_cm cm of snowfall at Halifax Stanfield airport, based on Environment and Climate Change Canada data.

The full analysis is in `notebooks/analysis.ipynb` and the dashboard. Contains information licenced under the Open Government Licence—Halifax. This project is independent and is not endorsed by Halifax Regional Municipality or Halifax Transit.
