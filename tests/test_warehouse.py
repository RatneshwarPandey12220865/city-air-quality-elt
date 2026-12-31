"""Runs against a real Postgres, on a day in 1999 that no real data uses."""

import os
from datetime import UTC, date, datetime, timedelta

import pytest

from airquality.config import SOURCES
from airquality.storage import RawStore
from airquality.warehouse import PostgresWarehouse

SOURCE = SOURCES["weather"]
DAY = date(1999, 1, 1)


def make_rows(value: float, hours: int = 24) -> list[tuple]:
    start = datetime(1999, 1, 1, tzinfo=UTC)
    n = len(SOURCE.variables)
    return [("test", start + timedelta(hours=h), DAY, *[value] * n) for h in range(hours)]


@pytest.fixture
def wh():
    if not os.environ.get("PGHOST"):
        pytest.skip("set PGHOST and friends to run the Postgres tests")
    with PostgresWarehouse() as warehouse:
        warehouse.create_tables()
        yield warehouse
        warehouse.conn.execute(f"delete from raw.{SOURCE.table} where reading_date = %s", (DAY,))


def summary(wh):
    return wh.conn.execute(
        f"select count(*), min(temperature_2m), max(temperature_2m) from raw.{SOURCE.table} "
        "where reading_date = %s",
        (DAY,),
    ).fetchone()


def test_loading_a_day_twice_keeps_one_copy_with_the_new_values(wh):
    wh.replace_day(SOURCE, DAY, make_rows(1.0))
    wh.replace_day(SOURCE, DAY, make_rows(2.0))
    assert summary(wh) == (24, 2.0, 2.0)


def test_failed_load_keeps_the_previous_data(wh):
    wh.replace_day(SOURCE, DAY, make_rows(1.0))
    broken = make_rows(2.0)
    broken.append(broken[0])  # duplicate key, rejected at the end of the COPY
    with pytest.raises(Exception, match="duplicate key"):
        wh.replace_day(SOURCE, DAY, broken)
    assert summary(wh) == (24, 1.0, 1.0)


def test_raw_store_overwrites(tmp_path):
    store = RawStore(str(tmp_path))
    store.write("weather", DAY, {"v": 1})
    store.write("weather", DAY, {"v": 2})
    assert store.read("weather", DAY) == {"v": 2}
    assert len(list(tmp_path.rglob("*.*"))) == 1
