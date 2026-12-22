-- The hour is the local clock hour of the scheduled departure. Trips after midnight belong to the
-- day type of the service date they started on.
select
    events.route_id,
    dates.day_type,
    events.scheduled_hour,
    {{ reliability_columns() }},
    {{ is_thin_sample() }} as is_thin_sample
from {{ ref('fct_stop_events') }} as events
inner join {{ ref('dim_dates') }} as dates on dates.service_date = events.service_date
group by all
