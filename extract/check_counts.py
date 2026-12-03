"""Data-quality check after dbt runs: row counts in raw vs. mart tables.

Fails (exit 1) if a table is empty or if fct_trips keeps less than 90% of the
raw rides (the rest are duplicates or invalid rides removed in stg_trips).

    python extract/check_counts.py
"""
import os
import sys

from sf import get_connection

DB = os.getenv("SNOWFLAKE_DATABASE", "DIVVY_DB")
TRIPS_RAW = os.getenv("TRIPS_RAW_TABLE", f"{DB}.RAW.DIVVY_TRIPS")  # Fivetran: e.g. DIVVY_DB.DIVVY_S3.DIVVY_TRIPS

QUERIES = {
    "raw_trips": f"select count(*) from {TRIPS_RAW}",
    "raw_weather": f"select count(*) from {DB}.RAW.WEATHER_DAILY",
    "raw_stations": f"select count(*) from {DB}.RAW.STATIONS",
    "fct_trips": f"select count(*) from {DB}.MARTS.FCT_TRIPS",
    "fct_daily_rides": f"select count(*) from {DB}.MARTS.FCT_DAILY_RIDES",
    "dim_station": f"select count(*) from {DB}.MARTS.DIM_STATION",
}


def main() -> int:
    conn = get_connection()
    counts = {}
    try:
        cur = conn.cursor()
        for name, sql in QUERIES.items():
            cur.execute(sql)
            counts[name] = cur.fetchone()[0]
            print(f"{name:16s} {counts[name]:>12,}")
    finally:
        conn.close()

    problems = [n for n, c in counts.items() if c == 0]
    kept = counts["fct_trips"] / max(counts["raw_trips"], 1)
    print(f"fct_trips keeps {kept:.1%} of raw rides")
    if kept < 0.9:
        problems.append("fct_trips kept < 90% of raw rides")
    if problems:
        print("CHECK FAILED:", problems)
        return 1
    print("All checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
