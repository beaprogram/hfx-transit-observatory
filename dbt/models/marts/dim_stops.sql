-- Stops used by buses, described by the newest schedule that contains them.
with served as (
    select
        stop_times.static_version,
        stop_times.stop_id,
        bool_or(stop_times.is_timepoint) as is_timepoint,
        count(distinct trips.route_id) as route_count,
        string_agg(distinct trips.route_id, ', ' order by trips.route_id) as routes
    from {{ ref('stg_stop_times') }} as stop_times
    inner join {{ ref('stg_trips') }} as trips
        on trips.static_version = stop_times.static_version
        and trips.trip_id = stop_times.trip_id
    inner join {{ ref('stg_routes') }} as routes
        on routes.static_version = trips.static_version
        and routes.route_id = trips.route_id
        and routes.route_mode = 'bus'
    group by stop_times.static_version, stop_times.stop_id
)

select
    stops.stop_id,
    stops.stop_name,
    stops.latitude,
    stops.longitude,
    served.is_timepoint,
    served.route_count,
    served.routes
from {{ ref('stg_stops') }} as stops
inner join served
    on served.static_version = stops.static_version
    and served.stop_id = stops.stop_id
inner join {{ ref('stg_static_versions') }} as versions
    on versions.static_version = stops.static_version
qualify row_number() over (partition by stops.stop_id order by versions.fetched_at desc) = 1
