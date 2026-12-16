-- No observed event may have a delay outside the sane range.
select stop_event_id, arrival_delay_seconds, departure_delay_seconds
from {{ ref('fct_stop_events') }}
where
    least(arrival_delay_seconds, departure_delay_seconds)
    < -{{ var('implausible_early_seconds') }}
    or greatest(arrival_delay_seconds, departure_delay_seconds)
    > {{ var('implausible_late_seconds') }}
