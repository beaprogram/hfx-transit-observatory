-- The last known state of each trip, used to recognise cancelled trips.
select
    service_date,
    trip_id,
    arg_max(trip_relationship, (last_seen_epoch, first_seen_epoch)) as trip_relationship,
    max(vehicle_id) is not null as had_vehicle
from {{ ref('stg_trip_updates') }}
group by service_date, trip_id
