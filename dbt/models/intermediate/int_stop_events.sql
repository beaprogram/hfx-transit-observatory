-- Scheduled stop events in the collection window, matched to what the realtime feed showed.
with scheduled as (
    select * from {{ ref('int_scheduled_stop_events') }} where is_in_collection_window
),

matched as (
    select
        scheduled.*,
        realtime.vehicle_id,
        realtime.arrival_epoch,
        realtime.departure_epoch,
        realtime.last_seen_epoch,
        realtime.stop_relationship,
        coalesce(realtime.is_final_estimate, false) as is_final_estimate,
        trips.trip_relationship,
        trips.had_vehicle,
        realtime.arrival_epoch - scheduled.scheduled_arrival_epoch as arrival_delay,
        realtime.departure_epoch - scheduled.scheduled_departure_epoch as departure_delay
    from scheduled
    left join {{ ref('int_realtime_stop_events') }} as realtime
        on realtime.service_date = scheduled.service_date
        and realtime.trip_id = scheduled.trip_id
        and realtime.stop_id = scheduled.stop_id
    left join {{ ref('int_trip_states') }} as trips
        on trips.service_date = scheduled.service_date
        and trips.trip_id = scheduled.trip_id
),

classified as (
    select
        *,
        median(case when is_final_estimate then departure_delay end) over (
            partition by service_date, trip_id
        ) as trip_median_delay
    from matched
),

with_status as (
    select
        *,
        case
            when trip_relationship = 'CANCELED' then 'cancelled'
            when stop_relationship = 'SKIPPED' then 'skipped'
            when not is_final_estimate then 'missing'
            when
                least(departure_delay, arrival_delay, trip_median_delay)
                < -{{ var('implausible_early_seconds') }}
                or greatest(departure_delay, arrival_delay)
                > {{ var('implausible_late_seconds') }}
                then 'implausible'
            else 'observed'
        end as event_status
    from classified
),

missing_gaps as (
    select
        events.service_date,
        events.trip_id,
        events.stop_id,
        arg_max(gaps.reason, gaps.duration_seconds) as gap_reason
    from with_status as events
    inner join {{ ref('stg_collector_gaps') }} as gaps
        on gaps.feed = 'trip_updates'
        -- Include buses that were due just before the gap and may have been a few minutes late.
        and gaps.gap_start_epoch <= events.scheduled_departure_epoch + 300
        and gaps.gap_end_epoch >= events.scheduled_departure_epoch - 60
    where events.event_status = 'missing'
    group by events.service_date, events.trip_id, events.stop_id
)

select
    events.* exclude (trip_median_delay),
    case
        when events.event_status <> 'missing' then null
        when gaps.gap_reason is not null then 'collector_gap'
        when events.trip_relationship is null then 'trip_not_in_feed'
        when not events.had_vehicle then 'no_bus_assigned'
        when events.departure_epoch is null then 'stop_not_in_feed'
        else 'tracking_lost'
    end as missing_reason,
    gaps.gap_reason
from with_status as events
left join missing_gaps as gaps
    on gaps.service_date = events.service_date
    and gaps.trip_id = events.trip_id
    and gaps.stop_id = events.stop_id
