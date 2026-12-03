-- Cleaned rides: one row per ride_id.
-- Divvy timestamps are already in Chicago local time.
-- Values are cast via ::varchar so this works whether Fivetran inferred types or not.

with source as (

    select * from {{ source('divvy', 'trips') }}

),

typed as (

    select
        trim(ride_id::varchar)                                   as ride_id,
        lower(trim(rideable_type::varchar))                      as bike_type,
        lower(trim(member_casual::varchar))                      as rider_type,
        try_to_timestamp_ntz(started_at::varchar)                as started_at,
        try_to_timestamp_ntz(ended_at::varchar)                  as ended_at,
        nullif(trim(start_station_id::varchar), '')              as start_station_id,
        nullif(trim(start_station_name::varchar), '')            as start_station_name,
        nullif(trim(end_station_id::varchar), '')                as end_station_id,
        nullif(trim(end_station_name::varchar), '')              as end_station_name,
        try_to_double(start_lat::varchar)                        as start_lat,
        try_to_double(start_lng::varchar)                        as start_lng,
        try_to_double(end_lat::varchar)                          as end_lat,
        try_to_double(end_lng::varchar)                          as end_lng
    from source
    where ride_id is not null

),

with_duration as (

    select
        *,
        datediff('second', started_at, ended_at) / 60.0          as duration_min
    from typed
    where started_at is not null
      and ended_at is not null

)

select
    ride_id,
    bike_type,
    rider_type,
    started_at,
    ended_at,
    started_at::date                                             as ride_date,
    hour(started_at)                                             as start_hour,
    dayofweekiso(started_at)                                     as start_day_of_week,  -- 1 = Monday
    start_station_id,
    start_station_name,
    end_station_id,
    end_station_name,
    start_lat,
    start_lng,
    end_lat,
    end_lng,
    round(duration_min, 2)                                       as duration_min
from with_duration
-- drop false starts / re-docks (< 1 min) and lost or stolen bikes (> 24 h)
where duration_min between 1 and 1440
  and started_at::date between '{{ var("start_date") }}' and '{{ var("end_date") }}'
qualify row_number() over (partition by ride_id order by started_at) = 1
