-- Daily weather at Halifax Stanfield airport, typed. Values flagged M (missing) are empty in the
-- published file and become null. T (trace) values are published as 0 and stay 0.
select
    weather_date::date as weather_date,
    climate_id,
    station_name,
    try_cast(nullif(max_temp_c, '') as double) as max_temp_c,
    try_cast(nullif(min_temp_c, '') as double) as min_temp_c,
    try_cast(nullif(total_snow_cm, '') as double) as total_snow_cm,
    nullif(total_snow_flag, '') as total_snow_flag,
    try_cast(nullif(total_precip_mm, '') as double) as total_precip_mm,
    nullif(total_precip_flag, '') as total_precip_flag,
    try_cast(nullif(snow_on_ground_cm, '') as double) as snow_on_ground_cm
from {{ source('raw', 'weather_daily') }}
