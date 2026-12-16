-- Scheduled stop events in the collection window, matched to what the realtime feed showed.
with scheduled as (
    select * from {{ ref('int_scheduled_stop_events') }} where is_in_collection_window
),

-- Nothing due during a collector gap is measured. A bus due in the gap is only seen if it was late
-- enough to still be on its way afterwards, so counting it would make the service look worse.
-- The margins cover buses that were due just before or after the gap.
in_gap as (
    select
        scheduled.service_date,
        scheduled.trip_id,
        scheduled.stop_id,
        arg_max(gaps.reason, gaps.duration_seconds) as gap_reason
    from scheduled
    inner join {{ ref('stg_collector_gaps') }} as gaps
        on gaps.feed = 'trip_updates'
        and gaps.gap_start_epoch <= scheduled.scheduled_departure_epoch + 300
        and gaps.gap_end_epoch >= scheduled.scheduled_departure_epoch - 60
    group by scheduled.service_date, scheduled.trip_id, scheduled.stop_id
),

matched as (
    select
        scheduled.*,
        in_gap.gap_reason as overlapping_gap_reason,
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
    left join in_gap
        on in_gap.service_date = scheduled.service_date
        and in_gap.trip_id = scheduled.trip_id
        and in_gap.stop_id = scheduled.stop_id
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
            when overlapping_gap_reason is not null or not is_final_estimate then 'missing'
            when
                least(departure_delay, arrival_delay, trip_median_delay)
                < -{{ var('implausible_early_seconds') }}
                or greatest(departure_delay, arrival_delay)
                > {{ var('implausible_late_seconds') }}
                then 'implausible'
            else 'observed'
        end as event_status
    from classified
)

select
    * exclude (trip_median_delay, overlapping_gap_reason),
    case
        when event_status <> 'missing' then null
        when overlapping_gap_reason is not null then 'collector_gap'
        when trip_relationship is null then 'trip_not_in_feed'
        when not had_vehicle then 'no_bus_assigned'
        when departure_epoch is null then 'stop_not_in_feed'
        else 'tracking_lost'
    end as missing_reason,
    case when event_status = 'missing' then overlapping_gap_reason end as gap_reason
from with_status
