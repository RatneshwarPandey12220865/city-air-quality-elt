"""Daily load of yesterday's readings, plus a manual backfill for a date range.

Airflow only orchestrates. The work happens in the airquality and dbt commands, which live
in their own virtualenv (/opt/elt) so their dependencies cannot clash with Airflow's.
"""

from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

ELT = "/opt/elt/bin"
DBT = f"cd /opt/project/dbt && {ELT}/dbt"

DEFAULT_ARGS = {
    "retries": 3,
    "retry_delay": timedelta(minutes=5),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(hours=1),
    "execution_timeout": timedelta(minutes=30),
}


def add_tasks(start: str, end: str) -> None:
    """fetch and load each source side by side, then build and test the models."""
    freshness = BashOperator(task_id="check_freshness", bash_command=f"{DBT} source freshness")
    build = BashOperator(task_id="dbt_build", bash_command=f"{DBT} build")
    for source in ("weather", "air_quality"):
        args = f"--source {source} --start {start} --end {end}"
        fetch = BashOperator(
            task_id=f"fetch_{source}", bash_command=f"{ELT}/airquality fetch {args}"
        )
        load = BashOperator(
            task_id=f"load_{source}",
            # An incomplete day fails here, and a plain retry would reread the same file.
            # So a retry fetches again first.
            bash_command=(
                "{% if ti.try_number > 1 %}"
                f"{ELT}/airquality fetch {args} && "
                "{% endif %}"
                f"{ELT}/airquality load {args}"
            ),
        )
        fetch >> load >> freshness
    freshness >> build


with DAG(
    dag_id="city_air_quality_daily",
    description="Yesterday's weather and air quality for every city",
    schedule="0 6 * * *",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    tags=["elt", "dbt"],
):
    # Cron runs are stamped with the time they fire, so "yesterday" is computed explicitly.
    # run_after is used because logical_date is empty for some manual runs.
    day = "{{ macros.ds_add(dag_run.run_after.strftime('%Y-%m-%d'), -1) }}"
    add_tasks(start=day, end=day)


with DAG(
    dag_id="city_air_quality_backfill",
    description="Reload any date range, 30 days per API call. Safe to repeat.",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    params={
        "start": Param("2025-12-30", type="string", format="date"),
        "end": Param("2026-12-29", type="string", format="date"),
    },
    tags=["elt", "dbt", "backfill"],
):
    add_tasks(start="{{ params.start }}", end="{{ params.end }}")
