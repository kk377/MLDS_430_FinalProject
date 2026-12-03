"""Trigger a Fivetran sync and wait until it finishes (used by Airflow).

Needs FIVETRAN_API_KEY, FIVETRAN_API_SECRET and FIVETRAN_CONNECTION_ID in .env.
The connection ID is shown in Fivetran under the connection's Setup tab.

    python extract/fivetran_sync.py
"""
import datetime as dt
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

API = "https://api.fivetran.com/v1/connections/{cid}"
HEADERS = {"Accept": "application/json;version=2"}


def parse_ts(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def main(timeout_min: int = 60) -> int:
    cid = os.environ["FIVETRAN_CONNECTION_ID"]
    auth = (os.environ["FIVETRAN_API_KEY"], os.environ["FIVETRAN_API_SECRET"])
    url = API.format(cid=cid)

    started = dt.datetime.now(dt.timezone.utc)
    r = requests.post(url + "/sync", json={"force": True}, auth=auth, headers=HEADERS, timeout=30)
    r.raise_for_status()
    print(f"Sync triggered for {cid} at {started:%H:%M:%S} UTC")

    deadline = time.time() + timeout_min * 60
    while time.time() < deadline:
        time.sleep(30)
        data = requests.get(url, auth=auth, headers=HEADERS, timeout=30).json()["data"]
        succeeded, failed = parse_ts(data.get("succeeded_at")), parse_ts(data.get("failed_at"))
        state = data.get("status", {}).get("sync_state")
        print(f"  sync_state={state} succeeded_at={succeeded} failed_at={failed}")
        if failed and failed > started:
            print("Fivetran sync FAILED")
            return 1
        if succeeded and succeeded > started:
            print("Fivetran sync succeeded")
            return 0
    print("Timed out waiting for Fivetran")
    return 1


if __name__ == "__main__":
    sys.exit(main())
