"""Needs Airflow, which does not support Windows. CI runs this on Linux."""

from pathlib import Path

import pytest

pytest.importorskip("airflow.models", reason="Airflow is not installed", exc_type=ImportError)


def test_dags_import_and_have_the_expected_shape():
    from airflow.dag_processing.dagbag import DagBag

    folder = Path(__file__).parents[1] / "airflow" / "dags"
    bag = DagBag(dag_folder=str(folder), include_examples=False)
    assert not bag.import_errors
    assert set(bag.dags) == {"city_air_quality_daily", "city_air_quality_backfill"}
    for dag in bag.dags.values():
        build = dag.get_task("dbt_build")
        assert build.upstream_task_ids == {"check_freshness"}
        assert all(t.retries == 3 for t in dag.tasks)
