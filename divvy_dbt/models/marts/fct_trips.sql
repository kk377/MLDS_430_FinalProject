-- One row per ride. Foreign keys: ride_date -> dim_date / dim_weather_day,
-- start_station_id / end_station_id -> dim_station.

select
    ride_id,
    ride_date,
    started_at,
    ended_at,
    start_hour,
    start_day_of_week,
    start_station_id,
    end_station_id,
    rider_type,
    bike_type,
    duration_min,
    -- straight-line distance; haversine() returns km
    round(haversine(start_lat, start_lng, end_lat, end_lng) * 0.621371, 2)  as distance_mi,
    start_station_id is not null
        and start_station_id = end_station_id                               as is_round_trip
from {{ ref('stg_trips') }}
