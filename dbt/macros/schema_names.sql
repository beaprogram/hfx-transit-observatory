{# Use "staging", "intermediate" and "marts" as they are, without the default "main_" prefix. #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ (custom_schema_name or target.schema) | trim }}
{%- endmacro %}
