-- One row per day of weather, with categories for the dashboard.

select
    weather_date,
    temp_max_f,
    temp_min_f,
    temp_avg_f,
    precip_in,
    snow_in,
    wind_avg_mph,
    coalesce(precip_in, 0) >= 0.01                  as is_wet_day,     -- any rain or melted snow
    coalesce(snow_in, 0) > 0                        as is_snow_day,
    case
        when coalesce(snow_in, 0) > 0               then 'Snow'
        when coalesce(precip_in, 0) >= 0.25         then 'Heavy rain'
        when coalesce(precip_in, 0) >= 0.01         then 'Light rain'
        else 'Dry'
    end                                             as precip_category,
    case
        when temp_avg_f < 32 then '1. Below 32°F'
        when temp_avg_f < 50 then '2. 32–49°F'
        when temp_avg_f < 70 then '3. 50–69°F'
        else                      '4. 70°F+'
    end                                             as temp_band
from {{ ref('stg_weather') }}
