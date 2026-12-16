select
    service_date,
    route_id,
    count(*) as headways_measured,
    round(avg(scheduled_headway_seconds), 1) as mean_scheduled_headway_seconds,
    round(avg(actual_headway_seconds), 1) as mean_actual_headway_seconds,
    {{ rate('is_adherent') }} as headway_adherence
from {{ ref('int_headways') }}
group by service_date, route_id
