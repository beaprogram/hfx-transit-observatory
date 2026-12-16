select
    static_version,
    trip_id,
    stop_id,
    stop_sequence::integer as stop_sequence,
    {{ gtfs_seconds('arrival_time') }} as arrival_seconds,
    {{ gtfs_seconds('departure_time') }} as departure_seconds,
    timepoint = '1' as is_timepoint
from {{ source('raw', 'stop_times') }}
