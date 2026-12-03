"""Extract daily weather for Chicago from the NOAA NCEI Access Data Service API
and load it into Snowflake (RAW.WEATHER_DAILY).

Station: Chicago O'Hare International Airport, GHCN-Daily ID USW00094846.
Fields: TMAX/TMIN (°F), PRCP (inches), SNOW (inches), AWND (avg wind, mph).
No API key is needed.

    python extract/load_weather.py --start 2026-01-01 --end 2026-06-30
"""
import argparse
import datetime as dt
import time

import pandas as pd
import requests
from snowflake.connector.pandas_tools import write_pandas

from sf import get_connection

API_URL = "https://www.ncei.noaa.gov/access/services/data/v1"
STATION = "USW00094846"
DATA_TYPES = ["TMAX", "TMIN", "PRCP", "SNOW", "AWND"]
TABLE = "WEATHER_DAILY"


def month_chunks(start: dt.date, end: dt.date):
    cur = start
    while cur <= end:
        next_month = (cur.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        yield cur, min(end, next_month - dt.timedelta(days=1))
        cur = next_month


def fetch(start: dt.date, end: dt.date) -> list[dict]:
    params = {
        "dataset": "daily-summaries",
        "stations": STATION,
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "dataTypes": ",".join(DATA_TYPES),
        "format": "json",
        "units": "standard",
    }
    for attempt in range(1, 4):
        try:
            resp = requests.get(API_URL, params=params, timeout=60)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            print(f"  attempt {attempt} failed: {e}")
            time.sleep(5 * attempt)
    raise RuntimeError(f"NOAA API failed for {start}..{end}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="2026-01-01")
    parser.add_argument("--end", default="2026-06-30")
    args = parser.parse_args()
    start, end = dt.date.fromisoformat(args.start), dt.date.fromisoformat(args.end)

    rows = []
    for s, e in month_chunks(start, end):
        chunk = fetch(s, e)
        print(f"{s:%Y-%m}: {len(chunk)} days")
        rows.extend(chunk)
        time.sleep(1)  # be polite to the API

    if not rows:
        raise SystemExit("NOAA returned no rows - check the dates.")

    df = pd.DataFrame(rows)
    for col in ["DATE", "STATION", *DATA_TYPES]:
        if col not in df.columns:
            df[col] = None  # a type can be missing for a whole month
    df = df[["DATE", "STATION", *DATA_TYPES]].astype("string")
    df = df.rename(columns={"DATE": "OBS_DATE"})  # avoid the reserved word DATE
    df["_LOADED_AT"] = pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_connection()
    try:
        ok, _, nrows, _ = write_pandas(conn, df, TABLE, auto_create_table=True,
                                       overwrite=True, quote_identifiers=False)
        print(f"Loaded {nrows} rows into RAW.{TABLE} (success={ok})")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
