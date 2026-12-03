-- Rides per date x hour of day x rider type x bike type.
-- Used for the hour x weekday heatmap (keeping the date lets the
-- dashboard's date filter apply to this chart too).

select
    t.ride_date,
    t.start_hour,
    cal.day_of_week,
    cal.day_name,
    cal.is_weekend,
    cal.season,
    t.rider_type,
    t.bike_type,
    count(*)                        as rides,
    round(sum(t.duration_min), 1)   as total_duration_min
from {{ ref('fct_trips') }} t
left join {{ ref('dim_date') }} cal
    on t.ride_date = cal.date_day
group by 1, 2, 3, 4, 5, 6, 7, 8
