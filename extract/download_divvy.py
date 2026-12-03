"""Download monthly Divvy trip files and stage them for loading.

Divvy publishes one zip per month at
https://divvy-tripdata.s3.amazonaws.com/YYYYMM-divvy-tripdata.zip

This script downloads each requested month, unzips the CSV into data/trips/,
and (by default) uploads it to your own S3 bucket, where the Fivetran S3
connector picks it up.

Examples:
    python extract/download_divvy.py --start 202601 --end 202606     # Jan-Jun 2026
    python extract/download_divvy.py --month latest                  # last month (used by Airflow)
    python extract/download_divvy.py --start 202601 --end 202606 --no-upload

Exit code 99 means the month is not published yet (Airflow marks the task skipped).
"""
import argparse
import datetime as dt
import io
import os
import sys
import zipfile
from pathlib import Path

import requests
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(REPO_ROOT / ".env")

BASE_URL = "https://divvy-tripdata.s3.amazonaws.com/{ym}-divvy-tripdata.zip"
DATA_DIR = REPO_ROOT / "data" / "trips"
NOT_PUBLISHED_EXIT_CODE = 99


def month_range(start: str, end: str) -> list[str]:
    y, m = int(start[:4]), int(start[4:])
    ey, em = int(end[:4]), int(end[4:])
    months = []
    while (y, m) <= (ey, em):
        months.append(f"{y}{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def previous_month() -> str:
    first_of_this_month = dt.date.today().replace(day=1)
    return (first_of_this_month - dt.timedelta(days=1)).strftime("%Y%m")


def download_month(ym: str) -> Path | None:
    """Download and unzip one month. Returns the CSV path, or None if not published."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DATA_DIR / f"{ym}-divvy-tripdata.csv"
    if out_path.exists():
        print(f"[{ym}] already downloaded: {out_path.name}")
        return out_path

    url = BASE_URL.format(ym=ym)
    print(f"[{ym}] downloading {url}")
    resp = requests.get(url, timeout=300)
    if resp.status_code in (403, 404):
        print(f"[{ym}] not published yet (HTTP {resp.status_code})")
        return None
    resp.raise_for_status()

    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        csv_names = [n for n in zf.namelist()
                     if n.lower().endswith(".csv") and not n.startswith("__MACOSX")]
        if not csv_names:
            raise RuntimeError(f"[{ym}] no CSV found in zip: {zf.namelist()}")
        with zf.open(csv_names[0]) as src, open(out_path, "wb") as dst:
            dst.write(src.read())
    print(f"[{ym}] saved {out_path.name} ({out_path.stat().st_size / 1e6:.1f} MB)")
    return out_path


def upload_to_s3(path: Path) -> None:
    import boto3  # imported here so --no-upload works without AWS set up

    bucket = os.environ["S3_BUCKET"]
    prefix = os.getenv("S3_PREFIX", "divvy/trips/").rstrip("/") + "/"
    key = prefix + path.name
    boto3.client("s3").upload_file(str(path), bucket, key)
    print(f"uploaded to s3://{bucket}/{key}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", help="first month, YYYYMM")
    parser.add_argument("--end", help="last month, YYYYMM")
    parser.add_argument("--month", help="a single month YYYYMM, or 'latest' for last month")
    parser.add_argument("--no-upload", action="store_true", help="only download, don't upload to S3")
    args = parser.parse_args()

    if args.month:
        months = [previous_month() if args.month == "latest" else args.month]
    elif args.start and args.end:
        months = month_range(args.start, args.end)
    else:
        parser.error("use --month, or --start and --end")

    missing = 0
    for ym in months:
        path = download_month(ym)
        if path is None:
            missing += 1
            continue
        if not args.no_upload:
            upload_to_s3(path)

    if missing == len(months):
        return NOT_PUBLISHED_EXIT_CODE
    return 0


if __name__ == "__main__":
    sys.exit(main())
