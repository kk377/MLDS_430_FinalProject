"""BACKUP loader: put the downloaded Divvy CSVs straight into Snowflake.

Use this only if the Fivetran S3 connector is not available. It loads every
CSV in data/trips/ into RAW.DIVVY_TRIPS with PUT + COPY INTO. COPY INTO
remembers which files it already loaded, so it is safe to run again.

    python extract/load_trips_snowflake.py
"""
from pathlib import Path

from sf import get_connection

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "trips"

CREATE_TABLE = """
create table if not exists DIVVY_TRIPS (
    RIDE_ID varchar, RIDEABLE_TYPE varchar, STARTED_AT varchar, ENDED_AT varchar,
    START_STATION_NAME varchar, START_STATION_ID varchar,
    END_STATION_NAME varchar, END_STATION_ID varchar,
    START_LAT varchar, START_LNG varchar, END_LAT varchar, END_LNG varchar,
    MEMBER_CASUAL varchar,
    _FILE varchar, _LOADED_AT timestamp_ntz default current_timestamp()
)
"""

COPY = """
copy into DIVVY_TRIPS (RIDE_ID, RIDEABLE_TYPE, STARTED_AT, ENDED_AT,
    START_STATION_NAME, START_STATION_ID, END_STATION_NAME, END_STATION_ID,
    START_LAT, START_LNG, END_LAT, END_LNG, MEMBER_CASUAL, _FILE)
from (
    select $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, metadata$filename
    from @DIVVY_TRIPS_STAGE
)
file_format = (type = csv skip_header = 1 field_optionally_enclosed_by = '"'
               null_if = ('') empty_field_as_null = true)
on_error = 'abort_statement'
"""


def main() -> None:
    files = sorted(DATA_DIR.glob("*.csv"))
    if not files:
        raise SystemExit(f"No CSVs in {DATA_DIR}. Run download_divvy.py --no-upload first.")

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(CREATE_TABLE)
        cur.execute("create stage if not exists DIVVY_TRIPS_STAGE")
        for f in files:
            print(f"PUT {f.name}")
            cur.execute(f"put 'file://{f.as_posix()}' @DIVVY_TRIPS_STAGE auto_compress=true overwrite=false")
        print("COPY INTO DIVVY_TRIPS ...")
        cur.execute(COPY)
        for row in cur.fetchall():
            print("  ", row[:4])
        cur.execute("select count(*) from DIVVY_TRIPS")
        print(f"RAW.DIVVY_TRIPS now has {cur.fetchone()[0]:,} rows")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
