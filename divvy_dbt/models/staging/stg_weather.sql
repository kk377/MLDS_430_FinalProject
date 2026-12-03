-- Daily weather at Chicago O'Hare, cast to numbers. Units: °F, inches, mph.

with typed as (

    select
        to_date(obs_date::varchar)            as weather_date,
        try_to_double(tmax::varchar)        as temp_max_f,
        try_to_double(tmin::varchar)        as temp_min_f,
        try_to_double(prcp::varchar)        as precip_in,
        try_to_double(snow::varchar)        as snow_in,
        try_to_double(awnd::varchar)        as wind_avg_mph
    from {{ source('raw', 'weather_daily') }}

)

select
    weather_date,
    temp_max_f,
    temp_min_f,
    round((temp_max_f + temp_min_f) / 2, 1) as temp_avg_f,
    precip_in,
    snow_in,
    wind_avg_mph
from typed
where weather_date is not null
qualify row_number() over (partition by weather_date order by weather_date) = 1
