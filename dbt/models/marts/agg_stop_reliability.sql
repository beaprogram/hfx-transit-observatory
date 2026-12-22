-- Rank 1 is the worst stop. Stops with too few observations are listed but not ranked.
with stops as (
    select
        stop_id,
        {{ reliability_columns() }},
        round(stddev_samp(departure_delay_seconds), 1) as stddev_delay_seconds,
        count(*) filter (where event_status = 'observed') < {{ var('min_stop_departures') }}
            as is_thin_sample
    from {{ ref('fct_stop_events') }}
    group by stop_id
),

ranks as (
    select
        stop_id,
        rank() over (order by median_delay_seconds desc) as delay_rank,
        rank() over (order by stddev_delay_seconds desc) as variability_rank
    from stops
    where observed_stop_events >= {{ var('min_stop_departures') }}
)

select
    stops.*,
    ranks.delay_rank,
    ranks.variability_rank,
    case
        when ranks.stop_id is not null
            then rank() over (
                order by ranks.delay_rank + ranks.variability_rank nulls last
            )
    end as reliability_rank
from stops
left join ranks on ranks.stop_id = stops.stop_id
