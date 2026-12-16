-- Every service date since collection started, with the schedule version that applied.
with bounds as (
    select
        min(service_date) as first_date,
        max(service_date) as last_date,
        min(first_seen_epoch) as collection_start_epoch,
        max(last_seen_epoch) as collection_end_epoch
    from {{ ref('stg_trip_updates') }}
),

dates as (
    select
        unnest(generate_series(first_date, last_date, interval 1 day))::date as service_date,
        collection_start_epoch,
        collection_end_epoch
    from bounds
)

select
    dates.service_date,
    versions.static_version,
    {{ service_day_start_epoch('dates.service_date') }} as day_start_epoch,
    dates.collection_start_epoch,
    dates.collection_end_epoch
from dates
cross join {{ ref('stg_static_versions') }} as versions
-- Use the newest schedule that was published by then. Before the first download, use the first one.
qualify row_number() over (
    partition by dates.service_date
    order by
        (versions.fetched_date <= dates.service_date
            and versions.feed_start_date <= dates.service_date) desc,
        case when versions.fetched_date <= dates.service_date then versions.fetched_at end
            desc nulls last,
        versions.fetched_at
) = 1
