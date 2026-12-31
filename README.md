# City weather and air quality: a daily ELT pipeline

**Which cities have the worst air, and how does the weather affect it?**

This pipeline loads hourly weather and air quality for 15 cities every day, tests the data, and models it to answer that question.

![Dashboard](docs/dashboard.png)

## What the data says

One year of hourly data, 30 December 2025 to 29 December 2026:

- **Delhi has the worst air**, with a mean PM2.5 of 88.8 µg/m³. Beijing (85.3), Lahore (75.3) and Jakarta (74.5) follow. London is the cleanest of the 15, at 8.5.
- **Wind clears the air.** In winds of 20 km/h or more, PM2.5 is 44% below that city's normal level for the month. In calm air it is 24% above.
- **Rain helps less.** In heavier rain, PM2.5 is 20% below normal.

Each hour is compared with the same city in the same month. Without that, the result could just mean that clean cities are windy. This still shows a link, not a cause.

The readings come from [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). They are gridded model estimates, not measurements from street-level sensors.

## How it works

```mermaid
flowchart LR
    api[Open-Meteo API] -->|fetch| raw[(Raw JSON by date<br/>local folder or GCS)]
    raw -->|load, replacing the day| wh[(Raw tables<br/>Postgres or BigQuery)]
    wh --> stg[dbt staging] --> marts[dbt facts, dimensions, marts]
    marts --> dash[Metabase or Looker Studio]
    airflow[Airflow] -. schedules and retries .-> api
```

| Part | Where |
| --- | --- |
| Fetch, raw storage and load | [src/airquality](src/airquality) |
| Models and tests | [dbt](dbt) |
| Daily and backfill DAGs | [airflow/dags/city_air_quality.py](airflow/dags/city_air_quality.py) |
| Dashboard as code | [dashboard/metabase_setup.py](dashboard/metabase_setup.py) |

Main tables: `fct_hourly_readings` (one row per city and hour), `dim_city`, `dim_date`, `mart_city_air_quality` and `mart_weather_effect`.

## Run it

### With Docker

```sh
docker compose up -d --build
```

1. Open Airflow at http://localhost:8080 and turn on both DAGs.
2. Trigger `city_air_quality_backfill` with the dates you want.
3. Build the dashboard: `pip install requests`, then `python dashboard/metabase_setup.py`. It prints the address and login.

### Without Docker

You need Python 3.11 to 3.13 and a Postgres database.

```sh
pip install -e ".[dbt,dev]"
export PGHOST=localhost PGPORT=5432 PGUSER=... PGPASSWORD=... PGDATABASE=airquality
airquality run --start 2025-12-30 --end 2026-12-29   # omit the dates to load yesterday
cd dbt && dbt build && dbt source freshness
```

In PowerShell, set variables with `$env:PGHOST = "localhost"`.

### On BigQuery

```sh
pip install -e ".[bigquery]"
gcloud auth application-default login
export WAREHOUSE=bigquery GCP_PROJECT=your-project RAW_URI=gs://your-bucket/raw
airquality run && cd dbt && dbt build
```

Then connect Looker Studio to the `analytics` dataset and chart `mart_city_air_quality` and `mart_weather_effect`.

## Data quality

`dbt build` runs 34 tests and stops before the marts if one fails upstream.

| Problem | Check |
| --- | --- |
| Missing values | `not_null`. The loader also rejects a day with missing hours in a key measurement |
| Duplicates | `unique` on a hash of city and hour, plus a primary key in Postgres |
| Impossible values | `within_range`, for example humidity from 0 to 100 |
| Missing hours | Every city must have 24 hours on every day in the range |
| Stale data | Source freshness (when we last loaded) and the age of the newest reading |

## Decisions

| Choice | Why | Instead of |
| --- | --- | --- |
| Replace a whole day in one atomic step | A rerun gives the same table, and also picks up corrected values | Appending and removing duplicates later |
| Keep raw JSON files | The warehouse can be rebuilt without calling the API again | Loading straight from the API |
| One historical-forecast endpoint for daily runs and backfills | Every row comes from the same dataset | The ERA5 archive, which lags by several days |
| Backfill 30 days per API call | 26 calls for a year of both sources, instead of 730 | One Airflow run per day |
| dbt in its own virtualenv | Airflow and dbt need different versions of shared libraries | One shared environment |
| Postgres locally, BigQuery in the cloud | Tests run free and offline. Four small macros cover the SQL differences | BigQuery only |

## What broke, and the fix

- **102% humidity.** The range test failed on real data: London, 5 January 2026, 04:00 UTC, between hours of 90% and 93%. The weather model overshoots slightly. Staging now turns values from 100 to 105 into 100, raw keeps the original, and anything higher still fails.
- **A key that changed with the timezone.** `reading_id` hashed a timestamp cast to text, and Postgres formats that in the session's timezone. The same row would have had a different key on a laptop in India and a server in UTC. It now hashes epoch seconds.

## Numbers

Measured on a Windows laptop (8 threads, 14 GB RAM) with Postgres 18.

| Measure | Result |
| --- | --- |
| Hourly rows in the fact table | 131,400 (15 cities × 365 days × 24 hours) |
| Raw files | 730 files, 18 MB |
| Reload a year from raw files | 15.4 s for 262,800 rows, with identical checksums before and after |
| One daily run, fetch and load | 3.4 s |
| `dbt build`, 8 models and seeds plus 34 tests | 8.7 s |
| Cost | Nothing. Open-Meteo is free for non-commercial use and needs no key |

## Limits

- Hours are in UTC, so a "day" is not the local day in each city.
- Three parts have not been run yet: the DAGs inside a live Airflow (they load, with the right order and dates), the Docker Compose stack, and BigQuery (its SQL has only been checked for syntax).
