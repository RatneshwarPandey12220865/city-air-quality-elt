"""Load one day into the raw tables by replacing that day's partition.

Both warehouses do the same thing: the day is swapped as one atomic step, so loading it
twice gives the same table as loading it once.
"""

import io
import json
import os
from datetime import UTC, date, datetime

from airquality.config import SOURCES, Source


def connect():
    kind = os.environ.get("WAREHOUSE", "postgres")
    if kind == "postgres":
        return PostgresWarehouse()
    if kind == "bigquery":
        return BigQueryWarehouse()
    raise ValueError(f"WAREHOUSE must be postgres or bigquery, not {kind!r}")


class PostgresWarehouse:
    def __init__(self, conninfo: str = ""):
        import psycopg

        # An empty conninfo makes libpq read PGHOST, PGUSER and the rest.
        self.conn = psycopg.connect(conninfo, autocommit=True)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.conn.close()

    def create_tables(self) -> None:
        with self.conn.transaction():
            # Two first-time loads can run at once; the lock stops them racing on CREATE.
            self.conn.execute("select pg_advisory_xact_lock(hashtext('airquality.create_tables'))")
            self.conn.execute("create schema if not exists raw")
            for source in SOURCES.values():
                variables = ", ".join(f"{v} double precision" for v in source.variables)
                self.conn.execute(
                    f"create table if not exists raw.{source.table} ("
                    "city_id text not null, reading_at timestamptz not null, "
                    f"reading_date date not null, {variables}, loaded_at timestamptz not null, "
                    "primary key (city_id, reading_at))"
                )
                self.conn.execute(
                    f"create index if not exists {source.table}_date_idx "
                    f"on raw.{source.table} (reading_date)"
                )

    def replace_day(self, source: Source, day: date, rows: list[tuple]) -> int:
        columns = ", ".join(("city_id, reading_at, reading_date", *source.variables, "loaded_at"))
        loaded_at = datetime.now(UTC)
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute(f"delete from raw.{source.table} where reading_date = %s", (day,))
            with cur.copy(f"copy raw.{source.table} ({columns}) from stdin") as copy:
                for row in rows:
                    copy.write_row((*row, loaded_at))
        return len(rows)


class BigQueryWarehouse:
    def __init__(self):
        from google.cloud import bigquery

        self.bq = bigquery
        self.location = os.environ.get("BQ_LOCATION", "US")
        self.client = bigquery.Client(
            project=os.environ.get("GCP_PROJECT") or None, location=self.location
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.client.close()

    def _schema(self, source: Source) -> list:
        field = self.bq.SchemaField
        return [
            field("city_id", "STRING", mode="REQUIRED"),
            field("reading_at", "TIMESTAMP", mode="REQUIRED"),
            field("reading_date", "DATE", mode="REQUIRED"),
            *(field(v, "FLOAT64") for v in source.variables),
            field("loaded_at", "TIMESTAMP", mode="REQUIRED"),
        ]

    def create_tables(self) -> None:
        dataset = self.bq.Dataset(f"{self.client.project}.raw")
        dataset.location = self.location
        self.client.create_dataset(dataset, exists_ok=True)
        for source in SOURCES.values():
            table = self.bq.Table(f"{self.client.project}.raw.{source.table}", self._schema(source))
            table.time_partitioning = self.bq.TimePartitioning(field="reading_date")
            table.clustering_fields = ["city_id"]
            self.client.create_table(table, exists_ok=True)

    def replace_day(self, source: Source, day: date, rows: list[tuple]) -> int:
        names = ("city_id", "reading_at", "reading_date", *source.variables, "loaded_at")
        loaded_at = datetime.now(UTC)
        body = "\n".join(
            json.dumps(dict(zip(names, (*row, loaded_at), strict=True)), default=str)
            for row in rows
        )
        # The $YYYYMMDD decorator with WRITE_TRUNCATE swaps exactly one partition, atomically.
        self.client.load_table_from_file(
            io.BytesIO(body.encode()),
            f"{self.client.project}.raw.{source.table}${day:%Y%m%d}",
            job_config=self.bq.LoadJobConfig(
                schema=self._schema(source),
                source_format=self.bq.SourceFormat.NEWLINE_DELIMITED_JSON,
                write_disposition=self.bq.WriteDisposition.WRITE_TRUNCATE,
                time_partitioning=self.bq.TimePartitioning(field="reading_date"),
                clustering_fields=["city_id"],
            ),
        ).result()
        return len(rows)
