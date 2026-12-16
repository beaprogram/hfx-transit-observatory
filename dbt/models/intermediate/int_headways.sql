-- Time between consecutive buses of the same route and direction at the same stop.
-- A gap is only measured when both buses were observed. Final stops are left out, because nobody
-- boards there.
with events as (
    select
        *,
        lag(scheduled_departure_epoch) over buses as previous_scheduled_epoch,
        lag(departure_epoch) over buses as previous_departure_epoch,
        lag(event_status) over buses as previous_status
    from {{ ref('int_stop_events') }}
    where stop_position <> 'last'
    window buses as (
        partition by service_date, route_id, direction_id, stop_id
        order by scheduled_departure_epoch, trip_id
    )
)

select
    service_date,
    route_id,
    direction_id,
    stop_id,
    trip_id,
    scheduled_departure_epoch,
    scheduled_departure_epoch - previous_scheduled_epoch as scheduled_headway_seconds,
    departure_epoch - previous_departure_epoch as actual_headway_seconds,
    abs(
        (departure_epoch - previous_departure_epoch)
        - (scheduled_departure_epoch - previous_scheduled_epoch)
    ) <= {{ var('headway_tolerance') }}
        * (scheduled_departure_epoch - previous_scheduled_epoch) as is_adherent
from events
where
    event_status = 'observed'
    and previous_status = 'observed'
    and scheduled_departure_epoch - previous_scheduled_epoch
    between 1 and {{ var('frequent_headway_seconds') }}
