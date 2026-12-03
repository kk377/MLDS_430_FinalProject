-- One row per station ID that appears in the trip data, enriched with GBFS
-- metadata (official name, coordinates, capacity).
-- Match order: trip station ID = GBFS short_name, then station name as a fallback.
-- Stations that closed before the GBFS snapshot keep coordinates from the trips.

with trip_endpoints as (

    select start_station_id as station_id, start_station_name as station_name,
           start_lat as lat, start_lng as lng
    from {{ ref('stg_trips') }}
    where start_station_id is not null

    union all

    select end_station_id, end_station_name, end_lat, end_lng
    from {{ ref('stg_trips') }}
    where end_station_id is not null

),

trip_stations as (

    select
        station_id,
        mode(station_name)      as trip_station_name,
        median(lat)             as trip_lat,
        median(lng)             as trip_lng,
        count(*)                as trip_endpoint_count
    from trip_endpoints
    group by station_id

),

gbfs_by_code as (

    select * from {{ ref('stg_stations') }}
    where short_name is not null
    qualify row_number() over (partition by short_name order by gbfs_station_id) = 1

),

gbfs_by_name as (

    select * from {{ ref('stg_stations') }}
    qualify row_number() over (partition by lower(station_name) order by gbfs_station_id) = 1

)

select
    t.station_id,
    coalesce(c.station_name, n.station_name, t.trip_station_name)   as station_name,
    coalesce(c.latitude, n.latitude, t.trip_lat)                     as latitude,
    coalesce(c.longitude, n.longitude, t.trip_lng)                   as longitude,
    coalesce(c.capacity, n.capacity)                                 as capacity,
    coalesce(c.gbfs_station_id, n.gbfs_station_id)                   as gbfs_station_id,
    case
        when c.gbfs_station_id is not null then 'short_name'
        when n.gbfs_station_id is not null then 'name'
        else 'unmatched'
    end                                                              as gbfs_match_method,
    t.trip_endpoint_count
from trip_stations t
left join gbfs_by_code c
    on t.station_id = c.short_name
left join gbfs_by_name n
    on c.gbfs_station_id is null
   and lower(t.trip_station_name) = lower(n.station_name)
