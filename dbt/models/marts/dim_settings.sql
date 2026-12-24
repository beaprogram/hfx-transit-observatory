-- One row with the limits and dates every result depends on, copied from dbt_project.yml, so the
-- notebook, the dashboard and the report never keep their own copy.
select
    {{ var('min_timepoint_arrivals') }} as min_timepoint_arrivals,
    {{ var('min_stop_departures') }} as min_stop_departures,
    {{ var('min_segment_trips') }} as min_segment_trips,
    {{ var('max_segments_per_route') }} as max_segments_per_route,
    {{ var('min_usable_up_share') }} as min_usable_up_share,
    {{ var('early_limit_seconds') }} as early_limit_seconds,
    {{ var('headline_late_limit_seconds') }} as headline_late_limit_seconds,
    {{ var('secondary_late_limit_seconds') }} as secondary_late_limit_seconds,
    {{ var('snow_day_min_snowfall_cm') }} as snow_day_min_snowfall_cm,
    {{ var('min_snow_days') }} as min_snow_days,
    '{{ var("collection_end") }}'::timestamp as collection_end_at,
    (select max(hour_start_at + to_seconds(collected_seconds)) from {{ ref('agg_collection_hours') }})
        as data_until_at,
    -- Built while the collector was still running: every number is preliminary.
    (current_timestamp at time zone 'America/Halifax') < '{{ var("collection_end") }}'::timestamp
        as is_preliminary
