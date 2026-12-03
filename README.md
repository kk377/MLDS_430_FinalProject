# Chicago Bike-Share & Weather: End-to-End Data Pipeline

**How do weather and time of day shape Divvy bike-share usage in Chicago?**

An end-to-end ELT pipeline that loads 6 months of Divvy rides (January–June 2026, roughly 2 million rows), Divvy station metadata and NOAA daily weather into Snowflake, models them with dbt, and visualizes the results in an interactive Streamlit app. Built for MLDS 430 (Data Warehousing), Fall 2026.

## Architecture

```mermaid
flowchart LR
    A[Divvy public S3<br/>monthly trip zips] -->|Python: download + unzip| B[My S3 bucket]
    B -->|Fivetran S3 connector| R[(Snowflake RAW)]
    C[Divvy GBFS API<br/>station_information] -->|Python + write_pandas| R
    D[NOAA NCEI API<br/>daily weather] -->|Python + write_pandas| R
    R -->|dbt staging views| S[(STAGING)]
    S -->|dbt mart tables + tests| M[(MARTS)]
    M --> T[Streamlit app]
    AF[Airflow DAG<br/>monthly] -.orchestrates.-> A & B & C & D & S
```

| Layer | Tool | What it does |
|---|---|---|
| Extract | Python, Fivetran | Downloads Divvy monthly files to S3; Fivetran loads them. Python calls the GBFS and NOAA APIs. |
| Store | Snowflake | `DIVVY_DB` with `RAW`, `STAGING` and `MARTS` schemas |
| Transform | dbt | 3 staging views, 7 mart tables, 32 tests, docs |
| Visualize | Streamlit + Plotly | Interactive app: KPIs, rides vs. weather, hour × weekday heatmap, station map; filters for date, rider type, bike type |
| Orchestrate | Airflow | Monthly DAG: download → Fivetran sync → APIs → `dbt build` → row-count check |

## Data sources

| Source | Access | Grain | Notes |
|---|---|---|---|
| [Divvy trip data](https://divvybikes.com/system-data) | Public S3 bucket, monthly zip | One row per ride | Jan – Jun 2026 (winter to summer) |
| Divvy GBFS `station_information` | REST API, no key | One row per station | Name, coordinates, capacity |
| [NOAA NCEI Access Data Service](https://www.ncei.noaa.gov/support/access-data-service-api-user-documentation) | REST API, no key | One row per day | Chicago O'Hare (USW00094846): TMAX, TMIN, PRCP, SNOW, AWND |

## dbt models

```
sources (RAW)          staging (views)        marts (tables)
divvy.trips      ───►  stg_trips      ──┬──►  fct_trips ──┬──► fct_daily_rides
raw.stations     ───►  stg_stations   ──┼──►  dim_station ├──► fct_hourly_rides
raw.weather_daily───►  stg_weather    ──┼──►  dim_weather_day └► fct_station_daily
                                        └──►  dim_date
```

- **stg_trips** – casts types, computes duration, removes duplicate `ride_id`s and rides < 1 min or > 24 h.
- **dim_station** – every station ID seen in trips, matched to GBFS on `short_name` (fallback: name).
- **dim_date / dim_weather_day** – calendar attributes; daily weather with temperature bands and rain/snow flags.
- **fct_trips** – one row per ride with duration and straight-line distance.
- **fct_daily_rides** – rides per day × rider type × bike type, joined to weather (main analysis table).
- **fct_hourly_rides** – rides per date × hour, for the heatmap.
- **fct_station_daily** – rides started/ended per station per day, for the map.

**Tests:** `unique` / `not_null` on every primary key, `accepted_values` (rider type, season, hour), `relationships` from facts to dimensions, plus singular tests that ride durations are in range and that daily totals reconcile with `fct_trips`.

## Repository layout

```
extract/                Python extract & load scripts
  download_divvy.py       Divvy monthly zip -> CSV -> my S3 bucket
  load_trips_snowflake.py backup trips loader (PUT + COPY INTO) if Fivetran is unavailable
  load_stations.py        GBFS API -> RAW.STATIONS
  load_weather.py         NOAA API -> RAW.WEATHER_DAILY
  fivetran_sync.py        trigger a Fivetran sync and wait (used by Airflow)
  check_counts.py         post-load row-count checks
snowflake/setup.sql     warehouse, database, schemas, role
divvy_dbt/              dbt project (models, tests, macros, profiles.yml)
airflow/dags/           monthly DAG
app/streamlit_app.py    Streamlit dashboard (reads the MARTS tables)
dashboard/              screenshots (app + dbt lineage)
```

## How to run

```bash
# 1. Python environment (Python 3.10+)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Credentials
cp .env.example .env          # then fill in Snowflake / AWS / Fivetran values

# 3. Snowflake: run snowflake/setup.sql in a worksheet (once)

# 4. Extract & load
python extract/download_divvy.py --start 202601 --end 202606   # -> S3, then sync in Fivetran
python extract/load_stations.py
python extract/load_weather.py --start 2026-01-01 --end 2026-06-30

# 5. Transform
set -a && source .env && set +a
cd divvy_dbt
dbt debug --profiles-dir .
dbt build --profiles-dir .            # run models + tests
dbt docs generate --profiles-dir . && dbt docs serve --profiles-dir .

# 6. Check
cd .. && python extract/check_counts.py

# 7. Dashboard
streamlit run app/streamlit_app.py
```

## Dashboard

Streamlit app with sidebar filters (date range, rider type, bike type):

- **KPIs** – total rides, average duration, member share, rides on wet vs. dry days
- **Weather** – daily rides vs. temperature over time, rides vs. temperature scatter with a linear fit, average rides by precipitation type
- **Time of day** – hour × weekday heatmaps for members and casual riders, hourly ride-share profiles
- **Stations** – map sized by rides started and colored by net bike flow, top-15 stations table

![dashboard](dashboard/dashboard.png)

![dbt lineage](dashboard/dbt_lineage.png)


## Key findings

Based on 2,451,955 Divvy rides from January to June 2026, joined with daily NOAA weather for Chicago:

1. **Temperature is the strongest driver of ridership.** Daily rides rise almost linearly with temperature: every 10°F warmer adds about **3,800 rides per day** (linear fit, r = 0.88). Ridership grows several-fold from the coldest January days to warm June days.

2. **Rain and snow cut ridership, but raw averages hide it.** Comparing averages directly makes rainy days look *busier* than dry days, because most rain falls in the warmer spring months while many dry days are cold winter days. After controlling for temperature and weekends, a rain or snow day has about **[−XX%] fewer rides** than a dry day at the same temperature.

3. **Members commute; casual riders ride for leisure.** Members account for **[XX%]** of rides and show clear weekday peaks at **[8] AM** and **[5] PM**. Casual riders ride most on **weekend afternoons**, and their rides are longer on average.

4. **Demand concentrates downtown and along the lakefront.** The busiest stations are **[Station 1]**, **[Station 2]** and **[Station 3]**. The net-flow map shows which stations steadily lose or gain bikes, which points to where rebalancing trucks are needed most.

**Data quality notes:** 97.3% of raw rides passed cleaning (duplicates and rides under 1 minute or over 24 hours were removed), and 97.5% of stations seen in the trip data were matched to the official GBFS station list.
