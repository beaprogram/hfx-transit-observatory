-- At least 98% of realtime bus stops must be in the schedule, with the same scheduled time.
-- Temporary detour stops are not in the schedule, which explains a small difference.
with compared as (
    select
        scheduled.trip_id is not null
        and scheduled.scheduled_departure_epoch = realtime.feed_scheduled_departure_epoch
            as is_match
    from {{ ref('int_realtime_stop_events') }} as realtime
    left join {{ ref('int_scheduled_stop_events') }} as scheduled
        on scheduled.service_date = realtime.service_date
        and scheduled.trip_id = realtime.trip_id
        and scheduled.stop_id = realtime.stop_id
    where realtime.departure_epoch is not null
)

select avg(is_match::integer) as match_rate
from compared
having match_rate < 0.98
