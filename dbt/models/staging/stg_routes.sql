select
    static_version,
    route_id,
    route_short_name,
    trim(route_long_name) as route_long_name,
    route_type::integer as route_type,
    case route_type when '3' then 'bus' when '4' then 'ferry' else 'other' end as route_mode
from {{ source('raw', 'routes') }}
