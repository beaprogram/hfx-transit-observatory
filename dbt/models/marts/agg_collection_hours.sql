-- One row per local clock hour since collection started: how long the collector was up, and how
-- many of the stop events scheduled in that hour were observed. It shows which hours the results
-- can speak for. Gaps come from the trip updates feed, the same rule int_stop_events uses.
with bounds as (
    select
        min(collection_start_epoch) as start_epoch,
        max(collection_end_epoch) - {{ var('settle_seconds') }} as end_epoch
    from {{ ref('int_service_dates') }}
),

-- Halifax is a whole number of hours from UTC, so UTC hour boundaries are local hour boundaries.
hours as (
    select
        hour_start_epoch,
        greatest(hour_start_epoch, start_epoch) as window_start,
        least(hour_start_epoch + 3600, end_epoch) as window_end
    from (
        select
            unnest(generate_series(start_epoch // 3600 * 3600, end_epoch - 1, 3600))
                as hour_start_epoch,
            start_epoch,
            end_epoch
        from bounds
    )
),

-- Merge gaps that overlap, so no second is counted twice.
gap_edges as (
    select
        gap_start_epoch,
        gap_end_epoch,
        reason,
        max(gap_end_epoch) over (
            order by gap_start_epoch rows between unbounded preceding and 1 preceding
        ) as previous_end
    from {{ ref('stg_collector_gaps') }}
    where feed = 'trip_updates'
),

gap_groups as (
    select
        *,
        sum(case when previous_end >= gap_start_epoch then 0 else 1 end) over (
            order by gap_start_epoch rows unbounded preceding
        ) as gap_group
    from gap_edges
),

gaps as (
    select
        min(gap_start_epoch) as gap_start_epoch,
        max(gap_end_epoch) as gap_end_epoch,
        arg_max(reason, gap_end_epoch - gap_start_epoch) as reason
    from gap_groups
    group by gap_group
),

hour_gaps as (
    select
        hours.hour_start_epoch,
        sum(
            least(gaps.gap_end_epoch, hours.window_end)
            - greatest(gaps.gap_start_epoch, hours.window_start)
        ) as gap_seconds,
        arg_max(
            gaps.reason,
            least(gaps.gap_end_epoch, hours.window_end)
            - greatest(gaps.gap_start_epoch, hours.window_start)
        ) as main_gap_reason
    from hours
    inner join gaps
        on gaps.gap_start_epoch < hours.window_end
        and gaps.gap_end_epoch > hours.window_start
    group by hours.hour_start_epoch
),

events as (
    select
        date_trunc('hour', scheduled_departure_at) as hour_start_at,
        {{ reliability_columns() }},
        {{ is_thin_sample() }} as is_thin_sample
    from {{ ref('fct_stop_events') }}
    group by 1
),

collected as (
    select
        {{ local_time('hours.hour_start_epoch') }} as hour_start_at,
        hours.window_end - hours.window_start as collected_seconds,
        coalesce(hour_gaps.gap_seconds, 0) as gap_seconds,
        hour_gaps.main_gap_reason
    from hours
    left join hour_gaps on hour_gaps.hour_start_epoch = hours.hour_start_epoch
)

select
    collected.hour_start_at,
    collected.hour_start_at::date as local_date,
    hour(collected.hour_start_at) as hour_of_day,
    dayname(collected.hour_start_at) as day_name,
    case when isodow(collected.hour_start_at) >= 6 then 'weekend' else 'weekday' end as day_type,
    case
        when collected.hour_start_at::date
            between '{{ var("holiday_start") }}'::date and '{{ var("holiday_end") }}'::date
            then 'holiday'
        else 'normal'
    end as service_period,
    collected.collected_seconds::bigint as collected_seconds,
    collected.gap_seconds::bigint as gap_seconds,
    (collected.collected_seconds - collected.gap_seconds)::bigint as up_seconds,
    round((collected.collected_seconds - collected.gap_seconds) / 3600, 4) as up_share,
    -- Usable: the collector was up for most of the clock hour, so its results can be trusted.
    (collected.collected_seconds - collected.gap_seconds) / 3600
        >= {{ var('min_usable_up_share') }} as is_usable,
    collected.main_gap_reason,
    coalesce(events.scheduled_stop_events, 0) as scheduled_stop_events,
    coalesce(events.collector_gap_events, 0) as collector_gap_events,
    coalesce(events.observed_stop_events, 0) as observed_stop_events,
    events.data_coverage,
    events.data_coverage_excl_gaps,
    coalesce(events.timepoint_events, 0) as timepoint_events,
    events.otp_headline,
    coalesce(events.is_thin_sample, true) as is_thin_sample
from collected
left join events on events.hour_start_at = collected.hour_start_at
