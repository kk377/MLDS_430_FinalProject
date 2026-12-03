-- Singular test: the daily aggregate must add up to the same number of rides
-- as fct_trips. Returns a row (= failure) if the totals differ.

with totals as (
    select
        (select count(*) from {{ ref('fct_trips') }})          as trips,
        (select sum(rides) from {{ ref('fct_daily_rides') }})  as daily_rides
)
select *
from totals
where trips != daily_rides
