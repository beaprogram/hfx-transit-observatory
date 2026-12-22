-- Delay added between two consecutive scheduled stops of a trip, per route, direction and stop
-- pair. A positive value means the bus lost time on that stretch. Rank 1 adds the most delay.
-- The stretch into each trip's last stop is left out: on about 7% of trips the time recorded there
-- jumps by more than 3 minutes, and it is not clear whether the bus really lost that time.
-- A segment is ranked only if it has enough observed trips and its route has enough data, and
-- the overall ranking takes at most a few segments from each route.
with segments as (
    select
        route_id,
        direction_id,
        lag(stop_id) over trip_order as from_stop_id,
        stop_id as to_stop_id,
        stop_position as to_position,
        departure_delay_seconds - lag(departure_delay_seconds) over trip_order
            as added_delay_seconds
    from {{ ref('fct_stop_events') }}
    window trip_order as (partition by service_date, trip_id order by stop_sequence)
),

grouped as (
    select
        route_id,
        direction_id,
        from_stop_id,
        to_stop_id,
        count(*) as observed_trips,
        round(median(added_delay_seconds), 1) as median_added_seconds,
        round(quantile_cont(added_delay_seconds, 0.9), 1) as p90_added_seconds,
        round(avg(added_delay_seconds), 1) as mean_added_seconds
    from segments
    where from_stop_id is not null and to_position <> 'last' and added_delay_seconds is not null
    group by all
),

flagged as (
    select
        grouped.*,
        grouped.observed_trips < {{ var('min_segment_trips') }} or routes.is_thin_sample
            as is_thin_sample
    from grouped
    inner join {{ ref('agg_route_reliability') }} as routes on routes.route_id = grouped.route_id
),

-- Rank within each route first, so one busy route cannot fill the whole ranking.
within_route as (
    select
        *,
        case
            when not is_thin_sample
                then row_number() over (
                    partition by route_id, is_thin_sample
                    order by median_added_seconds desc, p90_added_seconds desc, direction_id,
                        from_stop_id, to_stop_id
                )
        end as route_segment_rank
    from flagged
)

select
    *,
    case
        when route_segment_rank <= {{ var('max_segments_per_route') }}
            then row_number() over (
                partition by route_segment_rank <= {{ var('max_segments_per_route') }}
                order by median_added_seconds desc, p90_added_seconds desc, route_id,
                    direction_id, from_stop_id, to_stop_id
            )
    end as delay_rank
from within_route
