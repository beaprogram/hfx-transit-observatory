-- The same position can be stored twice around a collector restart, so keep one.
select
    vehicle_id,
    vehicle_timestamp as position_epoch,
    {{ local_time('vehicle_timestamp') }} as position_at,
    feed_timestamp as feed_epoch,
    trip_id,
    {{ gtfs_date('start_date') }} as service_date,
    route_id,
    latitude,
    longitude,
    bearing,
    speed_mps,
    stop_id,
    current_status,
    occupancy_status,
    collected_date
from {{ source('raw', 'rt_vehicle_positions') }}
qualify row_number() over (
    partition by vehicle_id, vehicle_timestamp order by feed_timestamp
) = 1
