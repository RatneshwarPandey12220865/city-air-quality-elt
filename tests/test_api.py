from datetime import date

import pytest

from airquality import api
from airquality.config import SOURCES, City, load_cities

WEATHER = SOURCES["weather"]
CITIES = [City("a", 1.0, 2.0), City("b", 3.0, 4.0)]


def response(days: list[str], value=1.0) -> dict:
    times = [f"{d}T{h:02d}:00" for d in days for h in range(24)]
    return {
        "latitude": 1.0,
        "hourly": {"time": times, **{v: [value] * len(times) for v in WEATHER.variables}},
    }


def test_range_is_split_into_one_document_per_day(monkeypatch):
    days = ["2026-01-01", "2026-01-02"]
    monkeypatch.setattr(api, "get_json", lambda *a, **k: [response(days), response(days)])
    docs = api.fetch_range(WEATHER, CITIES, date(2026, 1, 1), date(2026, 1, 2))
    assert sorted(docs) == [date(2026, 1, 1), date(2026, 1, 2)]
    rows = api.to_rows(WEATHER, docs[date(2026, 1, 2)])
    assert len(rows) == 48
    assert {r[0] for r in rows} == {"a", "b"}
    assert {r[1].date() for r in rows} == {date(2026, 1, 2)}


def test_wrong_number_of_cities_is_an_error(monkeypatch):
    monkeypatch.setattr(api, "get_json", lambda *a, **k: response(["2026-01-01"]))
    with pytest.raises(RuntimeError, match="asked for 2"):
        api.fetch_range(WEATHER, CITIES, date(2026, 1, 1), date(2026, 1, 1))


@pytest.mark.parametrize("damage", ["short", "null"])
def test_incomplete_day_is_rejected(damage):
    r = response(["2026-01-01"])
    if damage == "short":
        r["hourly"] = {k: v[:-1] for k, v in r["hourly"].items()}
    else:
        r["hourly"]["temperature_2m"][5] = None
    with pytest.raises(api.IncompleteDayError):
        api.to_rows(WEATHER, {"date": "2026-01-01", "cities": {"a": r}})


class FakeResponse:
    def __init__(self, status):
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise api.requests.HTTPError(str(self.status_code))

    def json(self):
        return {"ok": True}


def test_retries_rate_limit_then_succeeds(monkeypatch):
    replies, waits = [FakeResponse(429), FakeResponse(503), FakeResponse(200)], []
    monkeypatch.setattr(api.requests, "get", lambda *a, **k: replies.pop(0))
    assert api.get_json("u", {}, sleep=waits.append) == {"ok": True}
    assert waits == [60, 4]


def test_bad_request_is_not_retried(monkeypatch):
    calls = []
    monkeypatch.setattr(api.requests, "get", lambda *a, **k: calls.append(1) or FakeResponse(400))
    with pytest.raises(api.requests.HTTPError):
        api.get_json("u", {}, sleep=lambda _: None)
    assert len(calls) == 1


def test_city_ids_are_unique():
    ids = [c.city_id for c in load_cities()]
    assert 10 <= len(ids) <= 20
    assert len(ids) == len(set(ids))
