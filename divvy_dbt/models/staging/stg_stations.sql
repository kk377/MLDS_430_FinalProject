-- Current Divvy stations from GBFS. short_name is the ID that appears in trip data.

select
    station_id::varchar                         as gbfs_station_id,
    nullif(trim(short_name::varchar), '')       as short_name,
    trim(name::varchar)                         as station_name,
    try_to_double(lat::varchar)                 as latitude,
    try_to_double(lon::varchar)                 as longitude,
    try_to_number(capacity::varchar)            as capacity
from {{ source('raw', 'stations') }}
where station_id is not null
qualify row_number() over (partition by station_id order by station_id) = 1
