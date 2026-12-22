-- One row: the whole system over the whole collection period. The dashboard's headline numbers.
select
    min(service_date) as first_service_date,
    max(service_date) as last_service_date,
    count(distinct service_date) as service_days,
    count(distinct route_id) as routes,
    count(distinct case when event_status = 'observed' then service_date || trip_id end)
        as trips_observed,
    {{ reliability_columns() }}
from {{ ref('fct_stop_events') }}
