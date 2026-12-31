"""Open-Meteo client: fetch a date range for many cities and split it into days."""

import logging
import time
from datetime import UTC, date, datetime, timedelta

import requests

from airquality.config import City, Source

log = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}


class IncompleteDayError(RuntimeError):
    """The API answered, but hours are missing. Retrying later may fix it."""


def get_json(url: str, params: dict, attempts: int = 5, sleep=time.sleep):
    """GET with exponential backoff on network errors, rate limits and server errors."""
    for attempt in range(1, attempts + 1):
        try:
            resp = requests.get(url, params=params, timeout=60)
            if resp.status_code not in RETRY_STATUS:
                resp.raise_for_status()
                return resp.json()
            problem = f"HTTP {resp.status_code}"
            # Open-Meteo limits are per minute, so a 429 needs a longer wait.
            wait = 60 if resp.status_code == 429 else 2**attempt
        except (requests.ConnectionError, requests.Timeout) as exc:
            problem, wait = repr(exc), 2**attempt
        if attempt == attempts:
            raise RuntimeError(f"{url} failed after {attempts} attempts: {problem}")
        log.warning("%s from %s, retrying in %ss", problem, url, wait)
        sleep(wait)


def fetch_range(source: Source, cities: list[City], start: date, end: date) -> dict[date, dict]:
    """Return one raw document per day. All cities go in one request."""
    payload = get_json(
        source.url,
        {
            "latitude": ",".join(str(c.latitude) for c in cities),
            "longitude": ",".join(str(c.longitude) for c in cities),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "hourly": ",".join(source.variables),
            "timezone": "UTC",
        },
    )
    responses = payload if isinstance(payload, list) else [payload]
    if len(responses) != len(cities):
        raise RuntimeError(f"asked for {len(cities)} cities, got {len(responses)}")

    fetched_at = datetime.now(UTC).isoformat()
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    return {
        day: {
            "source": source.name,
            "date": day.isoformat(),
            "fetched_at": fetched_at,
            "cities": {
                c.city_id: _slice_day(r, day) for c, r in zip(cities, responses, strict=True)
            },
        }
        for day in days
    }


def _slice_day(response: dict, day: date) -> dict:
    """Keep the API's own shape, with the hourly arrays cut down to one day."""
    prefix = day.isoformat()
    keep = [i for i, t in enumerate(response["hourly"]["time"]) if t.startswith(prefix)]
    return {
        **response,
        "hourly": {k: [v[i] for i in keep] for k, v in response["hourly"].items()},
    }


def to_rows(source: Source, document: dict) -> list[tuple]:
    """Flatten one raw day to (city_id, reading_at, reading_date, *variables).

    Raises IncompleteDayError rather than loading a partial day.
    """
    day = document["date"]
    rows = []
    for city_id, response in document["cities"].items():
        hourly = response["hourly"]
        if len(hourly["time"]) != 24:
            raise IncompleteDayError(f"{source.name} {day} {city_id}: {len(hourly['time'])} hours")
        for name in source.required:
            missing = sum(v is None for v in hourly[name])
            if missing:
                raise IncompleteDayError(f"{source.name} {day} {city_id}: {missing} null {name}")
        for i, t in enumerate(hourly["time"]):
            reading_at = datetime.fromisoformat(t).replace(tzinfo=UTC)
            rows.append((city_id, reading_at, day, *(hourly[v][i] for v in source.variables)))
    return rows
