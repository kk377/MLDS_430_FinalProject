-- Calendar table covering every day from the first to the last ride.

with bounds as (

    select min(ride_date) as first_day, max(ride_date) as last_day
    from {{ ref('stg_trips') }}

),

spine as (

    select dateadd(day, row_number() over (order by seq4()) - 1, b.first_day) as date_day
    from table(generator(rowcount => 2000))
    cross join bounds b

)

select
    s.date_day,
    year(s.date_day)                                  as year,
    month(s.date_day)                                 as month,
    monthname(s.date_day)                             as month_name,
    to_char(s.date_day, 'YYYY-MM')                    as year_month,
    dayofweekiso(s.date_day)                          as day_of_week,   -- 1 = Monday
    dayname(s.date_day)                               as day_name,
    dayofweekiso(s.date_day) in (6, 7)                as is_weekend,
    case
        when month(s.date_day) in (12, 1, 2) then 'Winter'
        when month(s.date_day) in (3, 4, 5)  then 'Spring'
        when month(s.date_day) in (6, 7, 8)  then 'Summer'
        else 'Fall'
    end                                               as season
from spine s
cross join bounds b
where s.date_day <= b.last_day
