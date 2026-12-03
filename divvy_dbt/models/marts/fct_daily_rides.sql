-- Rides per day x rider type x bike type, joined to calendar and weather.
-- Main table for the "rides vs. weather" charts and the KPI cards.
-- In Tableau, average duration = SUM(total_duration_min) / SUM(rides).

with daily as (

    select
        ride_date,
        rider_type,
        bike_type,
        count(*)                    as rides,
        sum(duration_min)           as total_duration_min,
        sum(distance_mi)            as total_distance_mi
    from {{ ref('fct_trips') }}
    group by 1, 2, 3

)

select
    d.ride_date,
    d.rider_type,
    d.bike_type,
    d.rides,
    round(d.total_duration_min, 1)      as total_duration_min,
    round(d.total_distance_mi, 1)       as total_distance_mi,
    cal.day_name,
    cal.is_weekend,
    cal.month_name,
    cal.year_month,
    cal.season,
    w.temp_avg_f,
    w.temp_max_f,
    w.temp_min_f,
    w.precip_in,
    w.snow_in,
    w.wind_avg_mph,
    w.is_wet_day,
    w.is_snow_day,
    w.precip_category,
    w.temp_band
from daily d
left join {{ ref('dim_date') }} cal
    on d.ride_date = cal.date_day
left join {{ ref('dim_weather_day') }} w
    on d.ride_date = w.weather_date
