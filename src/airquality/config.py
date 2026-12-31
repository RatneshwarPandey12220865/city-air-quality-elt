"""Settings and the definition of each source."""

import csv
import os
from dataclasses import dataclass
from pathlib import Path

# The dbt seed is the only list of cities, so Python and dbt cannot disagree about it.
DEFAULT_CITIES_CSV = Path(__file__).resolve().parents[2] / "dbt" / "seeds" / "cities.csv"


@dataclass(frozen=True)
class City:
    city_id: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    variables: tuple[str, ...]
    # A day is rejected if any of these has a missing hour.
    required: tuple[str, ...]

    @property
    def table(self) -> str:
        return f"{self.name}_hourly"


SOURCES = {
    "weather": Source(
        name="weather",
        # Unlike the ERA5 archive, this endpoint also has yesterday, so the daily run and
        # the backfill read the same dataset.
        url="https://historical-forecast-api.open-meteo.com/v1/forecast",
        variables=(
            "temperature_2m",
            "relative_humidity_2m",
            "precipitation",
            "wind_speed_10m",
            "surface_pressure",
        ),
        required=("temperature_2m", "wind_speed_10m", "precipitation"),
    ),
    "air_quality": Source(
        name="air_quality",
        url="https://air-quality-api.open-meteo.com/v1/air-quality",
        variables=("pm2_5", "pm10", "nitrogen_dioxide", "ozone", "us_aqi"),
        required=("pm2_5", "pm10"),
    ),
}


def load_cities() -> list[City]:
    path = Path(os.environ.get("CITIES_CSV", DEFAULT_CITIES_CSV))
    with path.open(encoding="utf-8", newline="") as f:
        return [
            City(r["city_id"], float(r["latitude"]), float(r["longitude"]))
            for r in csv.DictReader(f)
        ]
