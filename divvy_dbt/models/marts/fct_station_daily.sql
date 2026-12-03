-- Rides started and ended per station per day, by rider type and bike type.
-- Joined to dim_station for the map (name, latitude, longitude, capacity).

with starts as (

    select ride_date, start_station_id as station_id, rider_type, bike_type,
           count(*) as rides_started
    from {{ ref('fct_trips') }}
    where start_station_id is not null
    group by 1, 2, 3, 4

),

ends as (

    select ride_date, end_station_id as station_id, rider_type, bike_type,
           count(*) as rides_ended
    from {{ ref('fct_trips') }}
    where end_station_id is not null
    group by 1, 2, 3, 4

),

combined as (

    select
        coalesce(s.ride_date, e.ride_date)      as ride_date,
        coalesce(s.station_id, e.station_id)    as station_id,
        coalesce(s.rider_type, e.rider_type)    as rider_type,
        coalesce(s.bike_type, e.bike_type)      as bike_type,
        coalesce(s.rides_started, 0)            as rides_started,
        coalesce(e.rides_ended, 0)              as rides_ended
    from starts s
    full outer join ends e
        on  s.ride_date  = e.ride_date
        and s.station_id = e.station_id
        and s.rider_type = e.rider_type
        and s.bike_type  = e.bike_type

)

select
    c.*,
    c.rides_ended - c.rides_started     as net_inflow,
    cal.season,
    st.station_name,
    st.latitude,
    st.longitude,
    st.capacity
from combined c
left join {{ ref('dim_date') }} cal
    on c.ride_date = cal.date_day
left join {{ ref('dim_station') }} st
    on c.station_id = st.station_id
