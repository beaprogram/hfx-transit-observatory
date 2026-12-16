select
    static_version,
    fetched_at,
    (fetched_at at time zone 'America/Halifax')::date as fetched_date,
    feed_version,
    {{ gtfs_date('feed_start_date') }} as feed_start_date,
    {{ gtfs_date('feed_end_date') }} as feed_end_date
from {{ source('raw', 'static_versions') }}
