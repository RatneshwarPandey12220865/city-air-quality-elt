"""Create the Metabase dashboard through its API, so it is versioned like the rest.

Safe to run again: it replaces the dashboard and its questions.
"""

import os
import time

import requests

URL = os.environ.get("METABASE_URL", "http://localhost:3000")
EMAIL = os.environ.get("METABASE_EMAIL", "admin@example.com")
PASSWORD = os.environ.get("METABASE_PASSWORD", "local-only-Pass1")
DASHBOARD = "City air quality"

# How Metabase itself reaches the warehouse. Inside Docker that is the service name.
WAREHOUSE = {
    "host": os.environ.get("METABASE_PGHOST", "postgres"),
    "port": int(os.environ.get("METABASE_PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "airquality"),
    "user": os.environ.get("PGUSER", "airquality"),
    "password": os.environ.get("PGPASSWORD", "airquality"),
    "schema-filters-type": "inclusion",
    "schema-filters-patterns": "analytics",
}

BLUE = "#3987e5"


def bars(x: str, y: str, y_title: str) -> dict:
    return {
        "graph.dimensions": [x],
        "graph.metrics": [y],
        "graph.show_values": True,
        "graph.x_axis.labels_enabled": False,
        "graph.y_axis.title_text": y_title,
        "series_settings": {y: {"color": BLUE}},
    }


def weather_effect(factor: str) -> str:
    return (
        "select substr(condition_label, 4) as condition, "
        "round(pm25_pct_vs_city_month::numeric, 1) as pct_vs_normal "
        f"from analytics.mart_weather_effect where factor = '{factor}' order by condition_label"
    )


# (title, chart type, column, row, width, height, settings, SQL)
CARDS = [
    (
        "Latest day loaded", "scalar", 0, 0, 8, 3, {},
        "select max(reading_date) as latest from analytics.fct_hourly_readings",
    ),
    (
        "Hourly readings", "scalar", 8, 0, 8, 3, {},
        "select count(*) as readings from analytics.fct_hourly_readings",
    ),
    (
        "Cities above the WHO guideline on most days", "scalar", 16, 0, 8, 3, {},
        "select count(*) as cities from analytics.mart_city_air_quality "
        "where share_days_above_who > 0.5",
    ),
    (
        "Which cities have the worst air? Mean PM2.5", "row", 0, 3, 12, 10,
        bars("city", "pm25", "Micrograms per cubic metre"),
        "select city_name as city, round(pm25_mean::numeric, 1) as pm25 "
        "from analytics.mart_city_air_quality order by pollution_rank",
    ),
    (
        "How the five worst cities change through the year", "line", 12, 3, 12, 10,
        {
            "graph.dimensions": ["month", "city"],
            "graph.metrics": ["pm25"],
            "graph.x_axis.labels_enabled": False,
            "graph.y_axis.title_text": "Monthly mean PM2.5",
        },
        "select d.month_start as month, m.city_name as city, "
        "round(avg(f.pm25_ugm3)::numeric, 1) as pm25 "
        "from analytics.fct_hourly_readings f "
        "join analytics.dim_date d on d.date_day = f.reading_date "
        "join analytics.mart_city_air_quality m on m.city_id = f.city_id "
        "where m.pollution_rank <= 5 "
        "and d.month_start > (select min(month_start) from analytics.dim_date) "
        "group by 1, 2 order by 1, 2",
    ),
    (
        "Wind: PM2.5 compared with the city's normal month (%)", "bar", 0, 13, 12, 7,
        bars("condition", "pct_vs_normal", "% above or below normal"),
        weather_effect("wind"),
    ),
    (
        "Rain: PM2.5 compared with the city's normal month (%)", "bar", 12, 13, 12, 7,
        bars("condition", "pct_vs_normal", "% above or below normal"),
        weather_effect("rain"),
    ),
]  # fmt: skip


class Metabase:
    def __init__(self):
        self.session = requests.Session()

    def call(self, method: str, path: str, **body):
        response = self.session.request(method, f"{URL}/api/{path}", json=body or None, timeout=60)
        if not response.ok:
            raise RuntimeError(f"{method} {path}: {response.status_code} {response.text[:500]}")
        return response.json() if response.content else None

    def wait_until_ready(self) -> None:
        for _ in range(90):
            try:
                if self.session.get(f"{URL}/api/health", timeout=5).ok:
                    return
            except requests.RequestException:
                pass
            time.sleep(2)
        raise RuntimeError(f"Metabase at {URL} did not start within 3 minutes")

    def log_in(self) -> None:
        """Create the admin account on first use, then log in."""
        properties = self.call("GET", "session/properties")
        if not properties.get("has-user-setup"):
            self.call(
                "POST",
                "setup",
                token=properties["setup-token"],
                user={
                    "email": EMAIL,
                    "password": PASSWORD,
                    "first_name": "Local",
                    "last_name": "Admin",
                    "site_name": "Air quality",
                },
                prefs={"site_name": "Air quality", "allow_tracking": False},
            )
        session = self.call("POST", "session", username=EMAIL, password=PASSWORD)
        self.session.headers["X-Metabase-Session"] = session["id"]


def main() -> None:
    mb = Metabase()
    mb.wait_until_ready()
    mb.log_in()

    databases = {d["name"]: d["id"] for d in mb.call("GET", "database")["data"]}
    database_id = (
        databases.get("Warehouse")
        or mb.call("POST", "database", name="Warehouse", engine="postgres", details=WAREHOUSE)["id"]
    )

    # Archiving a dashboard does not archive its questions, so do both.
    titles = {c[0] for c in CARDS}
    for card in mb.call("GET", "card"):
        if card["name"] in titles:
            mb.call("PUT", f"card/{card['id']}", archived=True)
    for dashboard in mb.call("GET", "dashboard"):
        if dashboard["name"] == DASHBOARD:
            mb.call("PUT", f"dashboard/{dashboard['id']}", archived=True)

    placed = []
    for number, (title, display, col, row, width, height, settings, sql) in enumerate(CARDS, 1):
        card = mb.call(
            "POST",
            "card",
            name=title,
            display=display,
            visualization_settings=settings,
            dataset_query={
                "type": "native",
                "database": database_id,
                "native": {"query": sql},
            },
        )
        placed.append(
            {
                "id": -number,  # negative ids mean "new" to Metabase
                "card_id": card["id"],
                "col": col,
                "row": row,
                "size_x": width,
                "size_y": height,
            }
        )
    dashboard_id = mb.call("POST", "dashboard", name=DASHBOARD)["id"]
    mb.call("PUT", f"dashboard/{dashboard_id}", dashcards=placed)
    print(f"{URL}/dashboard/{dashboard_id}  (log in as {EMAIL} / {PASSWORD})")


if __name__ == "__main__":
    main()
