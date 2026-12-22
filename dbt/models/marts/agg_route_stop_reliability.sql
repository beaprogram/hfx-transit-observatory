-- Reliability at each stop of a route, per direction, in the usual stop order. Used to show where
-- delay builds up along a route.
select
    route_id,
    direction_id,
    stop_id,
    quantile_disc(stop_sequence, 0.5) as typical_stop_sequence,
    bool_or(stop_position = 'last') as is_last_stop,
    {{ reliability_columns() }},
    count(*) filter (where event_status = 'observed') < {{ var('min_stop_departures') }}
        as is_thin_sample
from {{ ref('fct_stop_events') }}
group by route_id, direction_id, stop_id
