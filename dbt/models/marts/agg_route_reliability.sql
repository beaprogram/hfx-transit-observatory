-- One row per route over the whole collection period. Rank 1 has the lowest on-time performance.
-- Routes with too few timepoint arrivals are listed but not ranked, so a small sample can never
-- lead a headline.
with routes as (
    select
        route_id,
        {{ reliability_columns() }},
        {{ is_thin_sample() }} as is_thin_sample,
        -- Minutes behind schedule, summed over every observed stop. Early buses count as zero.
        round(sum(greatest(departure_delay_seconds, 0)) / 60, 1) as late_minutes
    from {{ ref('fct_stop_events') }}
    group by route_id
),

totals as (
    select
        sum(late_minutes) as late_minutes,
        sum(observed_stop_events) as observed_stop_events
    from routes
)

select
    routes.*,
    round(routes.late_minutes / nullif(totals.late_minutes, 0), 4) as lateness_share,
    round(routes.observed_stop_events / nullif(totals.observed_stop_events, 0), 4) as event_share,
    case
        when not routes.is_thin_sample
            then row_number() over (
                partition by routes.is_thin_sample order by routes.otp_headline, routes.route_id
            )
    end as otp_rank
from routes
cross join totals
