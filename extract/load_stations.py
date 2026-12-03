"""Extract Divvy station metadata from the GBFS station_information feed
and load it into Snowflake (RAW.STATIONS). No API key is needed.

    python extract/load_stations.py
"""
import os

import pandas as pd
import requests
from snowflake.connector.pandas_tools import write_pandas

from sf import get_connection

GBFS_URL = os.getenv(
    "DIVVY_GBFS_STATION_URL",
    "https://gbfs.lyft.com/gbfs/2.3/chi/en/station_information.json",
)
COLUMNS = ["station_id", "short_name", "name", "lat", "lon", "capacity", "region_id"]
TABLE = "STATIONS"


def main() -> None:
    resp = requests.get(GBFS_URL, timeout=60)
    resp.raise_for_status()
    payload = resp.json()
    stations = payload["data"]["stations"]
    print(f"GBFS returned {len(stations)} stations")

    df = pd.DataFrame(stations)
    for col in COLUMNS:
        if col not in df.columns:
            df[col] = None
    df = df[COLUMNS].astype("string")
    df.columns = [c.upper() for c in df.columns]
    df["FEED_LAST_UPDATED"] = str(payload.get("last_updated"))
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
