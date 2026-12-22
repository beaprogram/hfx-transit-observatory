-- The whole system per service date.
select
    events.service_date,
    dates.day_type,
    dates.service_period,
    dates.is_complete_day,
    {{ reliability_columns() }},
    {{ is_thin_sample() }} as is_thin_sample
from {{ ref('fct_stop_events') }} as events
inner join {{ ref('dim_dates') }} as dates on dates.service_date = events.service_date
group by all
