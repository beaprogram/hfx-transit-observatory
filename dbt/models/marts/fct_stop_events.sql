-- One row per trip, stop and service date. Delays are filled in only for observed events.
with events as (
    select
        *,
        event_status = 'observed' as is_observed
    from {{ ref('int_stop_events') }}
),

alerts as (
    select
        events.service_date,
        events.trip_id,
        events.stop_id,
        bool_or(alerts.is_detour) as has_route_detour,
        bool_or(alerts.stop_id = events.stop_id) as has_stop_alert
    from events
    inner join {{ ref('int_alert_periods') }} as alerts
        on alerts.route_id = events.route_id
        and events.scheduled_departure_epoch >= alerts.start_epoch
        and (alerts.end_epoch is null or events.scheduled_departure_epoch <= alerts.end_epoch)
    group by events.service_date, events.trip_id, events.stop_id
),

delays as (
    select
        *,
        case when is_observed then arrival_delay end as arrival_delay_seconds,
        case when is_observed then departure_delay end as departure_delay_seconds
    from events
)

select
    md5(concat_ws('|', delays.service_date, delays.trip_id, delays.stop_id)) as stop_event_id,
    delays.service_date,
    delays.route_id,
    delays.direction_id,
    delays.trip_id,
    delays.stop_id,
    delays.stop_sequence,
    delays.stop_position,
    delays.is_timepoint,
    delays.vehicle_id,
    {{ local_time('delays.scheduled_arrival_epoch') }} as scheduled_arrival_at,
    {{ local_time('delays.scheduled_departure_epoch') }} as scheduled_departure_at,
    hour({{ local_time('delays.scheduled_departure_epoch') }}) as scheduled_hour,
    case when delays.is_observed then {{ local_time('delays.arrival_epoch') }} end
        as observed_arrival_at,
    case when delays.is_observed then {{ local_time('delays.departure_epoch') }} end
        as observed_departure_at,
    delays.arrival_delay_seconds,
    delays.departure_delay_seconds,
    delays.event_status,
    delays.missing_reason,
    delays.gap_reason,
    case
        when delays.is_timepoint
            then {{ within_limits(
                'delays.arrival_delay_seconds', var('headline_late_limit_seconds')
            ) }}
    end as is_on_time_headline,
    {{ within_limits('delays.departure_delay_seconds', var('secondary_late_limit_seconds')) }}
        as is_on_time_secondary,
    case
        when delays.departure_delay_seconds < -{{ var('early_limit_seconds') }} then 'early'
        when delays.departure_delay_seconds > {{ var('secondary_late_limit_seconds') }} then 'late'
        when delays.departure_delay_seconds is not null then 'on_time'
    end as punctuality,
    coalesce(alerts.has_route_detour, false) as has_route_detour,
    coalesce(alerts.has_stop_alert, false) as has_stop_alert
from delays
left join alerts
    on alerts.service_date = delays.service_date
    and alerts.trip_id = delays.trip_id
    and alerts.stop_id = delays.stop_id
