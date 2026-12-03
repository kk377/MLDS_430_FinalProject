-- Singular test: fails if any ride in fct_trips is shorter than 1 minute
-- or longer than 24 hours (stg_trips should have removed these).

select ride_id, duration_min
from {{ ref('fct_trips') }}
where duration_min < 1
   or duration_min > 1440
