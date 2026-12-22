-- Usable hours and coverage per local calendar date.
select
    local_date,
    any_value(day_name) as day_name,
    any_value(day_type) as day_type,
    any_value(service_period) as service_period,
    round(sum(collected_seconds) / 3600, 1) as hours_in_window,
    round(sum(up_seconds) / 3600, 1) as hours_up,
    count(*) filter (where is_usable) as usable_hours,
    sum(scheduled_stop_events) as scheduled_stop_events,
    sum(collector_gap_events) as collector_gap_events,
    sum(observed_stop_events) as observed_stop_events,
    round(sum(observed_stop_events) / nullif(sum(scheduled_stop_events), 0), 4) as data_coverage,
    round(
        sum(observed_stop_events)
        / nullif(sum(scheduled_stop_events) - sum(collector_gap_events), 0),
        4
    ) as data_coverage_excl_gaps,
    sum(timepoint_events) as timepoint_events
from {{ ref('agg_collection_hours') }}
group by local_date
