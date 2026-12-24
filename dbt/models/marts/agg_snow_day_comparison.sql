-- One row: on-time performance and median delay on snow days against other days.
-- The 95% interval of the difference comes from resampling whole trips: each resample gives every
-- trip a Poisson(1) weight (a Poisson bootstrap). The weights come from a hash, not a random
-- generator, so every build gives the same interval. Trips on the same day share the same
-- weather, so the interval is too narrow when there are few snow days: below min_snow_days the
-- result is a thin sample and never counts as a clear difference.
with events as (
    select events.*, weather.is_snow_day
    from {{ ref('fct_stop_events') }} as events
    inner join {{ ref('dim_weather_day') }} as weather using (service_date)
    where weather.is_snow_day is not null
),

groups as (
    select
        is_snow_day,
        count(distinct service_date) as days,
        count(distinct case when event_status = 'observed' then service_date || trip_id end)
            as trips_observed,
        count(is_on_time_headline) as timepoint_events,
        avg(is_on_time_headline::integer) as otp_headline,
        median(departure_delay_seconds) as median_delay_seconds
    from events
    group by is_snow_day
),

trips as (
    select
        service_date,
        trip_id,
        is_snow_day,
        count(*) as timepoints,
        count(*) filter (where is_on_time_headline) as on_time,
        row_number() over (order by service_date, trip_id) as trip_number
    from events
    where is_on_time_headline is not null
    group by service_date, trip_id, is_snow_day
),

draws as (
    select
        replicates.range as replicate,
        trips.is_snow_day,
        trips.timepoints,
        trips.on_time,
        (hash(replicates.range, trips.trip_number, 'snow') % 1000000) / 1000000.0 as draw
    from range({{ var('bootstrap_samples') }}) as replicates
    cross join trips
),

weighted as (
    select
        replicate,
        is_snow_day,
        timepoints,
        on_time,
        -- Poisson(1) by its cumulative probabilities: 0, 1, 2, ... copies of the trip.
        case
            when draw < 0.367879 then 0
            when draw < 0.735759 then 1
            when draw < 0.919699 then 2
            when draw < 0.981012 then 3
            when draw < 0.996340 then 4
            when draw < 0.999406 then 5
            else 6
        end as weight
    from draws
),

resampled as (
    select
        replicate,
        sum(weight * on_time) filter (where is_snow_day)
        / nullif(sum(weight * timepoints) filter (where is_snow_day), 0)
        - sum(weight * on_time) filter (where not is_snow_day)
        / nullif(sum(weight * timepoints) filter (where not is_snow_day), 0) as difference
    from weighted
    group by replicate
),

bounds as (
    select
        quantile_cont(difference, 0.025) as low,
        quantile_cont(difference, 0.975) as high
    from resampled
),

compared as (
    select
        coalesce(snow.days, 0) as snow_days,
        coalesce(other.days, 0) as other_days,
        snow.trips_observed as snow_day_trips,
        other.trips_observed as other_day_trips,
        coalesce(snow.timepoint_events, 0) as snow_day_timepoint_events,
        coalesce(other.timepoint_events, 0) as other_day_timepoint_events,
        snow.otp_headline as otp_snow_days,
        other.otp_headline as otp_other_days,
        snow.median_delay_seconds as median_delay_snow_days_seconds,
        other.median_delay_seconds as median_delay_other_days_seconds,
        bounds.low,
        bounds.high
    from bounds
    left join groups as snow on snow.is_snow_day
    left join groups as other on not other.is_snow_day
)

select
    {{ var('snow_day_min_snowfall_cm') }} as snow_day_min_snowfall_cm,
    snow_days,
    other_days,
    (select count(*) from {{ ref('dim_weather_day') }} where is_snow_day is null)
        as days_without_weather,
    snow_day_trips,
    other_day_trips,
    snow_day_timepoint_events,
    other_day_timepoint_events,
    round(otp_snow_days, 4) as otp_snow_days,
    round(otp_other_days, 4) as otp_other_days,
    round(otp_snow_days - otp_other_days, 4) as otp_difference,
    round(low, 4) as otp_difference_low,
    round(high, 4) as otp_difference_high,
    round(median_delay_snow_days_seconds, 1) as median_delay_snow_days_seconds,
    round(median_delay_other_days_seconds, 1) as median_delay_other_days_seconds,
    snow_days < {{ var('min_snow_days') }} or other_days < {{ var('min_snow_days') }}
        as is_thin_sample,
    coalesce(
        snow_days >= {{ var('min_snow_days') }}
        and other_days >= {{ var('min_snow_days') }}
        and (low > 0 or high < 0),
        false
    ) as is_clear_difference
from compared
