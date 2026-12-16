with gaps as (
    select
        dates.service_date,
        sum(
            greatest(
                0,
                least(gaps.gap_end_epoch, span.last_epoch)
                - greatest(gaps.gap_start_epoch, span.first_epoch)
            )
        ) as gap_seconds
    from {{ ref('int_service_dates') }} as dates
    inner join (
        select
            service_date,
            min(scheduled_departure_epoch) as first_epoch,
            max(scheduled_departure_epoch) as last_epoch
        from {{ ref('int_scheduled_stop_events') }}
        group by service_date
    ) as span on span.service_date = dates.service_date
    inner join {{ ref('stg_collector_gaps') }} as gaps on gaps.feed = 'trip_updates'
    group by dates.service_date
),

spans as (
    select
        service_date,
        min(scheduled_departure_epoch) as first_epoch,
        max(scheduled_departure_epoch) as last_epoch,
        bool_and(is_in_collection_window) as is_fully_in_window
    from {{ ref('int_scheduled_stop_events') }}
    group by service_date
)

select
    dates.service_date,
    dates.static_version,
    dayname(dates.service_date) as day_name,
    case when isodow(dates.service_date) >= 6 then 'weekend' else 'weekday' end as day_type,
    case
        when dates.service_date
            between '{{ var("holiday_start") }}'::date and '{{ var("holiday_end") }}'::date
            then 'holiday'
        else 'normal'
    end as service_period,
    {{ local_time('spans.first_epoch') }} as first_scheduled_at,
    {{ local_time('spans.last_epoch') }} as last_scheduled_at,
    coalesce(gaps.gap_seconds, 0)::bigint as collector_gap_seconds,
    -- Use only complete days when comparing whole days with each other.
    spans.is_fully_in_window
        and coalesce(gaps.gap_seconds, 0)
        <= {{ var('max_gap_share') }} * (spans.last_epoch - spans.first_epoch)
        as is_complete_day
from {{ ref('int_service_dates') }} as dates
inner join spans on spans.service_date = dates.service_date
left join gaps on gaps.service_date = dates.service_date
