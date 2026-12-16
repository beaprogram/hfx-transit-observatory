select
    static_version,
    trip_id,
    route_id,
    service_id,
    trim(trip_headsign) as trip_headsign,
    nullif(direction_id, '')::integer as direction_id,
    nullif(block_id, '') as block_id
from {{ source('raw', 'trips') }}
