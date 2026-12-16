{% macro within_limits(delay, late_limit) -%}
    ({{ delay }} between -{{ var('early_limit_seconds') }} and {{ late_limit }})
{%- endmacro %}

{# Share of true values among the non-null ones, from 0 to 1. Null when there is nothing to count. #}
{% macro rate(condition) -%}
    round(avg(({{ condition }})::integer), 4)
{%- endmacro %}

{# The columns that every reliability table shares, so they are always calculated the same way. #}
{% macro reliability_columns() -%}
    count(*) as scheduled_stop_events,
    count(*) filter (where event_status = 'observed') as observed_stop_events,
    {{ rate("event_status = 'observed'") }} as data_coverage,
    count(is_on_time_headline) as timepoint_events,
    count(*) filter (where is_on_time_headline) as timepoint_events_on_time,
    {{ rate('is_on_time_headline') }} as otp_headline,
    count(*) filter (where is_on_time_secondary) as stop_events_on_time,
    {{ rate('is_on_time_secondary') }} as otp_secondary,
    {{ rate("punctuality = 'early'") }} as early_share,
    {{ rate("punctuality = 'late'") }} as late_share,
    round(avg(departure_delay_seconds), 1) as mean_delay_seconds,
    round(median(departure_delay_seconds), 1) as median_delay_seconds,
    round(quantile_cont(departure_delay_seconds, 0.9), 1) as p90_delay_seconds
{%- endmacro %}
