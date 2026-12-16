{# GTFS times can pass 24:00:00, for example 25:10:00 for a trip that runs past midnight. #}
{% macro gtfs_seconds(column) -%}
    (split_part({{ column }}, ':', 1)::integer * 3600
        + split_part({{ column }}, ':', 2)::integer * 60
        + split_part({{ column }}, ':', 3)::integer)
{%- endmacro %}

{# GTFS counts from noon minus 12 hours, which is midnight except on days when the clocks change. #}
{% macro service_day_start_epoch(date_column) -%}
    (epoch(({{ date_column }}::timestamp + interval 12 hour) at time zone 'America/Halifax')::bigint
        - 43200)
{%- endmacro %}

{% macro local_time(epoch_column) -%}
    (to_timestamp({{ epoch_column }}) at time zone 'America/Halifax')
{%- endmacro %}

{% macro gtfs_date(column) -%}
    strptime({{ column }}, '%Y%m%d')::date
{%- endmacro %}
