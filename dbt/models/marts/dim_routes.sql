-- Bus routes, described by the newest schedule that contains them.
select
    routes.route_id,
    routes.route_short_name,
    routes.route_long_name,
    routes.route_short_name || ' ' || routes.route_long_name as route_label
from {{ ref('stg_routes') }} as routes
inner join {{ ref('stg_static_versions') }} as versions
    on versions.static_version = routes.static_version
where routes.route_mode = 'bus'
qualify row_number() over (partition by routes.route_id order by versions.fetched_at desc) = 1
