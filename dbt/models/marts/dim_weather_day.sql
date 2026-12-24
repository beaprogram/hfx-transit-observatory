-- One row per service date: the weather that day at Halifax Stanfield airport. Weather columns
-- are null until Environment Canada has published the day.
select
    dates.service_date,
    weather.max_temp_c,
    weather.min_temp_c,
    weather.total_snow_cm,
    weather.total_snow_flag = 'T' as is_trace_snow,
    weather.total_precip_mm,
    weather.snow_on_ground_cm,
    weather.total_snow_cm >= {{ var('snow_day_min_snowfall_cm') }} as is_snow_day,
    weather.station_name as weather_station
from {{ ref('dim_dates') }} as dates
left join {{ ref('stg_weather_daily') }} as weather on weather.weather_date = dates.service_date
