"""Shared Snowflake connection helper.

Reads credentials from the .env file in the repo root. Supports either
key-pair auth (SNOWFLAKE_PRIVATE_KEY_PATH) or password auth (SNOWFLAKE_PASSWORD).
"""
import os
from pathlib import Path

import snowflake.connector
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(REPO_ROOT / ".env")


def env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None or value == "":
        raise SystemExit(f"Missing environment variable {name}. Check your .env file.")
    return value


def get_connection(schema: str | None = None):
    params = dict(
        account=env("SNOWFLAKE_ACCOUNT"),
        user=env("SNOWFLAKE_USER"),
        role=env("SNOWFLAKE_ROLE", "DIVVY_ROLE"),
        warehouse=env("SNOWFLAKE_WAREHOUSE", "DIVVY_WH"),
        database=env("SNOWFLAKE_DATABASE", "DIVVY_DB"),
        schema=schema or env("SNOWFLAKE_RAW_SCHEMA", "RAW"),
    )
    key_path = os.getenv("SNOWFLAKE_PRIVATE_KEY_PATH")
    if key_path:
        params["authenticator"] = "SNOWFLAKE_JWT"
        params["private_key_file"] = os.path.expanduser(key_path)
        if os.getenv("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE"):
            params["private_key_file_pwd"] = os.getenv("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE")
    else:
        params["password"] = env("SNOWFLAKE_PASSWORD")
    return snowflake.connector.connect(**params)
