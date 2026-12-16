-- One row per version of an estimate, with the first and last time the feed showed it.
select
    trip_id,
    {{ gtfs_date('start_date') }} as service_date,
    route_id,
    -- A trip without a bus repeats the schedule. Those times are not observations.
    nullif(vehicle_id, '') as vehicle_id,
    trip_relationship,
    stop_relationship,
    stop_sequence as feed_stop_sequence,
    stop_id,
    arrival_time as arrival_epoch,
    departure_time as departure_epoch,
    scheduled_arrival_time as scheduled_arrival_epoch,
    scheduled_departure_time as scheduled_departure_epoch,
    first_seen_at as first_seen_epoch,
    last_seen_at as last_seen_epoch,
    collected_date
from {{ source('raw', 'rt_trip_updates') }}
where trip_id <> '' and start_date <> ''
