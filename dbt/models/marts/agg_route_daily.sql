select
    events.service_date,
    events.route_id,
    dates.day_type,
    dates.service_period,
    dates.is_complete_day,
    count(distinct events.trip_id) as trips_scheduled,
    count(distinct case when events.event_status = 'observed' then events.trip_id end)
        as trips_observed,
    count(distinct case when events.event_status = 'cancelled' then events.trip_id end)
        as trips_cancelled,
    {{ reliability_columns() }},
    {{ is_thin_sample() }} as is_thin_sample
from {{ ref('fct_stop_events') }} as events
inner join {{ ref('dim_dates') }} as dates on dates.service_date = events.service_date
group by all
