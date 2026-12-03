-- One-time Snowflake setup. Run in a Snowflake worksheet as ACCOUNTADMIN.
-- Replace <YOUR_USER> with your Snowflake username.

use role accountadmin;

-- Compute (XSMALL + auto-suspend keeps credit use low)
create warehouse if not exists DIVVY_WH
    warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = true initially_suspended = true;

-- Storage: RAW = loaded data, STAGING / MARTS = built by dbt
create database if not exists DIVVY_DB;
create schema if not exists DIVVY_DB.RAW;
create schema if not exists DIVVY_DB.STAGING;
create schema if not exists DIVVY_DB.MARTS;

-- A role for the project (Python loaders, dbt and Tableau all use it)
create role if not exists DIVVY_ROLE;
grant usage on warehouse DIVVY_WH to role DIVVY_ROLE;
grant all on database DIVVY_DB to role DIVVY_ROLE;
grant all on all schemas in database DIVVY_DB to role DIVVY_ROLE;
grant all on future schemas in database DIVVY_DB to role DIVVY_ROLE;
grant all on future tables in database DIVVY_DB to role DIVVY_ROLE;
grant all on future views in database DIVVY_DB to role DIVVY_ROLE;
grant role DIVVY_ROLE to user <YOUR_USER>;

-- Fivetran: if your Fivetran destination uses its own role (e.g. FIVETRAN_ROLE),
-- let it write into DIVVY_DB and let DIVVY_ROLE read what it writes:
-- grant usage, create schema on database DIVVY_DB to role FIVETRAN_ROLE;
-- grant usage on all schemas in database DIVVY_DB to role DIVVY_ROLE;
-- grant select on future tables in database DIVVY_DB to role DIVVY_ROLE;

-- Optional key-pair auth (recommended: Snowflake requires MFA for password logins).
-- Generate a key on your laptop (see README), then paste the public key here:
-- alter user <YOUR_USER> set rsa_public_key = 'MIIBIjANBgkq...';
