-- The final realtime state of each trip and stop.
--
-- The match uses the stop id, not the stop sequence. When a detour adds temporary stops, the feed
-- renumbers every later stop, and the sequence then points to the wrong scheduled stop.
with updates as (
    select * from {{ ref('stg_trip_updates') }}
),

estimates as (
    select
        *,
        lag(departure_epoch) over versions as previous_departure_epoch
    from updates
    where
        stop_relationship = 'SCHEDULED'
        and vehicle_id is not null
        and arrival_epoch is not null
        and departure_epoch is not null
    window versions as (
        partition by service_date, trip_id, stop_id order by first_seen_epoch, last_seen_epoch
    )
),

numbered as (
    select
        *,
        sum(
            (first_seen_epoch
                > previous_departure_epoch + {{ var('late_revision_seconds') }})::integer
        ) over (
            partition by service_date, trip_id, stop_id
            order by first_seen_epoch, last_seen_epoch
            rows between unbounded preceding and current row
        ) as late_revisions
    from estimates
),

final_estimates as (
    select *
    from numbered
    where coalesce(late_revisions, 0) = 0
    qualify row_number() over (
        partition by service_date, trip_id, stop_id
        order by last_seen_epoch desc, first_seen_epoch desc
    ) = 1
),

stop_states as (
    select
        service_date,
        trip_id,
        stop_id,
        arg_max(stop_relationship, (last_seen_epoch, first_seen_epoch)) as stop_relationship
    from updates
    group by service_date, trip_id, stop_id
)

select
    states.service_date,
    states.trip_id,
    states.stop_id,
    states.stop_relationship,
    estimates.vehicle_id,
    estimates.arrival_epoch,
    estimates.departure_epoch,
    estimates.scheduled_departure_epoch as feed_scheduled_departure_epoch,
    estimates.last_seen_epoch,
    estimates.last_seen_epoch
        >= estimates.departure_epoch - {{ var('observed_lead_seconds') }} as is_final_estimate
from stop_states as states
left join final_estimates as estimates
    on estimates.service_date = states.service_date
    and estimates.trip_id = states.trip_id
    and estimates.stop_id = states.stop_id
