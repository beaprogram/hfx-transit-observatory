-- When each alert applied, and to which route and stop. stop_id is null if it names only a route.
with feed as (
    select max(last_seen_epoch) as latest_epoch from {{ ref('stg_alerts') }}
),

periods as (
    select
        alerts.alert_id,
        alerts.effect,
        alerts.informed_entities,
        coalesce(period.start_time, alerts.first_seen_epoch) as start_epoch,
        -- Many alerts have no real end date, so they end when they leave the feed. Unchanged alerts
        -- are saved once an hour, so a recent one still counts as open.
        case
            when alerts.last_seen_epoch >= feed.latest_epoch - 7200 then period.end_time
            else least(coalesce(period.end_time, alerts.last_seen_epoch), alerts.last_seen_epoch)
        end as end_epoch
    from {{ ref('stg_alerts') }} as alerts
    cross join feed
    cross join unnest(alerts.active_periods) as periods (period)
)

select distinct
    alert_id,
    effect = 'DETOUR' as is_detour,
    entity.route_id as route_id,
    entity.stop_id as stop_id,
    start_epoch,
    end_epoch
from periods
cross join unnest(informed_entities) as entities (entity)
where entity.route_id is not null
