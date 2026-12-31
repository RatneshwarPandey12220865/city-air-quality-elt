"""Command line entry point. Airflow calls the same commands you run by hand."""

import argparse
import logging
import sys
import time
from datetime import UTC, date, datetime, timedelta

from airquality import api, warehouse
from airquality.config import SOURCES, load_cities
from airquality.storage import RawStore

log = logging.getLogger("airquality")

CHUNK_DAYS = 30


def yesterday() -> date:
    return datetime.now(UTC).date() - timedelta(days=1)


def fetch(source_name: str, start: date, end: date) -> None:
    """Save raw JSON, asking the API for up to CHUNK_DAYS days at a time."""
    source, cities, store = SOURCES[source_name], load_cities(), RawStore()
    while start <= end:
        stop = min(start + timedelta(days=CHUNK_DAYS - 1), end)
        for day, document in api.fetch_range(source, cities, start, stop).items():
            store.write(source.name, day, document)
        log.info("fetched %s %s to %s for %d cities", source.name, start, stop, len(cities))
        start = stop + timedelta(days=1)


def load(source_name: str, start: date, end: date) -> list[str]:
    """Load each day from raw storage. Returns the days that were incomplete."""
    source, store = SOURCES[source_name], RawStore()
    total, incomplete = 0, []
    with warehouse.connect() as wh:
        wh.create_tables()
        for i in range((end - start).days + 1):
            day = start + timedelta(days=i)
            try:
                rows = api.to_rows(source, store.read(source.name, day))
            except api.IncompleteDayError as exc:
                log.error("skipped incomplete day: %s", exc)
                incomplete.append(str(exc))
                continue
            total += wh.replace_day(source, day, rows)
    log.info("loaded %d %s rows, %s to %s", total, source.name, start, end)
    return incomplete


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="airquality", description=__doc__)
    parser.add_argument("command", choices=["fetch", "load", "run"], help="run = fetch, then load")
    parser.add_argument("--source", choices=[*SOURCES], help="default: all sources")
    parser.add_argument("--start", type=date.fromisoformat, help="default: yesterday (UTC)")
    parser.add_argument("--end", type=date.fromisoformat, help="default: same as --start")
    args = parser.parse_args(argv)

    start = args.start or yesterday()
    end = args.end or start
    if end < start:
        parser.error("--end is before --start")

    began, incomplete = time.perf_counter(), []
    for name in [args.source] if args.source else SOURCES:
        if args.command in ("fetch", "run"):
            fetch(name, start, end)
        if args.command in ("load", "run"):
            incomplete += load(name, start, end)
    log.info("finished in %.1fs", time.perf_counter() - began)
    # A non-zero exit makes Airflow retry, by which time the API may have the missing hours.
    return 1 if incomplete else 0


if __name__ == "__main__":
    sys.exit(main())
