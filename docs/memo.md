# Where to start improving bus reliability (preliminary)

**To:** Halifax Transit Operations
**From:** HFX Transit Reliability Observatory, an independent analysis of Halifax Transit's open data
**Data:** December 15 to December 21, 2026 (7 service days, 9,880 observed trips)

> **Preliminary.** Based on data up to December 21, 2026, 23:27. Collection runs until the end of service on January 30, 2027, and every number here will be recalculated when it ends.

## Summary

Measured by Halifax Transit's own standard, **62.6% of timepoint arrivals were on time**, 22.4 points below the 85% target. The published result for April to June 2025 was 72%; the periods differ, so the comparison shows scale, not a trend. The shortfall is concentrated in a few routes, in spare time at the end of the line, and on a few stretches of road, which makes it practical to act on.

## Recommendations

1. **Review running times on the least reliable routes first.** The 10 least reliable routes with enough data cause **47.1% of all minutes late** while carrying 29.7% of observed stop events. Start with 72 Portland Hills (49.0% on time), 9B Herring Cove (49.2% on time) and 3 CrossTown (52.3% on time): compare their scheduled running times with the observed ones, segment by segment.

2. **Move spare time from the end of the line to where delay builds.** **36.6% of arrivals at the last stop were more than 1 minute early**, so many schedules hold more time at the end of the trip than buses need. Without last stops, on-time performance would be 69.1%. The most padded routes with enough data are 84 Glendale Express (74.5%), 55 Port Wallace (67.9%) and 1 Spring Garden (62.3%). Departures more than 1 minute early before the last stop are less common (4.7%), so moving that spare time to the stretches in recommendation 4 would raise on-time performance without making buses leave early.

3. **Plan weekday peak running times separately.** At weekday peak hours (07:00 to 08:59 and 15:00 to 17:59), 59.7% of timepoint arrivals were on time, against 63.8% at other weekday hours: -4.1 points (95% interval -5.4 to -2.7). The interval leaves out zero, so the peak is reliably worse. The weakest weekday hours with enough data are 17:00 (48.3%), 18:00 (48.5%) and 19:00 (50.5%).

4. **Target the stretches of road where buses lose time.** Buses lose the most time between Windmill Rd After Victoria Rd (8514) to Marketplace Dr After Bancroft Ln Bay 3 (2034) on route 84 (233 seconds per trip, 62 trips), Mumford Rd After Chebucto Rd (7275) to Mumford Terminal Bay 2 (8640) on route 24 (229 seconds per trip, 65 trips) and Thistle St After Victoria Rd (8389) to Bridge Terminal Bay 11 (7611) on route 10C (228 seconds per trip, 93 trips). The least reliable stop is Herring Cove Rd Before Lynnett Rd (6898), where the median bus is 4.2 minutes late and the delay varies by 16.8 minutes. These are the places to test transit signal priority, queue jumps or longer scheduled running times.

## How to read these numbers

- On time means arriving between 1 minute early and 3 minutes late at a timepoint, Halifax Transit's standard for conventional buses. Terminals are timepoints, so the last stop of each trip counts.
- The data was collected on a laptop, so it covers 64 of 146 hours. Buses due while the collector was down are left out rather than counted as missing or late. While it was running, 91.3% of scheduled stop events were observed (39.3% of all scheduled stop events).
- Rankings include only routes with at least 200 timepoint arrivals, stops with at least 200 observed departures and road segments with at least 50 observed trips, at most 3 per route. 29 routes do not have enough data yet and are not ranked.
- Observed times are the realtime feed's own estimates, not a separate measurement.

The full analysis is in `notebooks/analysis.ipynb` and the dashboard. Contains information licenced under the Open Government Licence—Halifax. This project is independent and is not endorsed by Halifax Regional Municipality or Halifax Transit.
