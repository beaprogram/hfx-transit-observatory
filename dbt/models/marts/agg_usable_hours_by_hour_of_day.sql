-- For each clock hour, how often the collector was up for it, split by weekday and weekend, and how
-- much data that hour contributes to the results.
select
    hour_of_day,
    count(*) as days_in_window,
    count(*) filter (where is_usable) as usable_days,
    round(count(*) filter (where is_usable) / count(*), 4) as usable_share,
    round(avg(is_usable::integer) filter (where day_type = 'weekday'), 4) as usable_share_weekday,
    round(avg(is_usable::integer) filter (where day_type = 'weekend'), 4) as usable_share_weekend,
    round(avg(up_share), 4) as mean_up_share,
    sum(scheduled_stop_events) as scheduled_stop_events,
    sum(observed_stop_events) as observed_stop_events,
    round(sum(observed_stop_events) / nullif(sum(scheduled_stop_events), 0), 4) as data_coverage,
    round(
        sum(observed_stop_events)
        / nullif(sum(scheduled_stop_events) - sum(collector_gap_events), 0),
        4
    ) as data_coverage_excl_gaps,
    sum(timepoint_events) as timepoint_events,
    sum(timepoint_events) < {{ var('min_timepoint_arrivals') }} as is_thin_sample
from {{ ref('agg_collection_hours') }}
group by hour_of_day
