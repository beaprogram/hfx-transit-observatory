select
    static_version,
    stop_id,
    trim(stop_name) as stop_name,
    stop_lat::double as latitude,
    stop_lon::double as longitude
from {{ source('raw', 'stops') }}
