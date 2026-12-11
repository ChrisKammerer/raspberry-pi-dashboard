"""Turn what a user types ("Auburn, AL", "36830") into coordinates + time zone."""

from dataclasses import dataclass

import requests

from dashboard.fetchers.base import get_env

WEATHERAPI_URL = "https://api.weatherapi.com/v1"


class LocationNotFound(Exception):
    pass


@dataclass
class ResolvedLocation:
    name: str
    latitude: float
    longitude: float
    timezone: str


def resolve_location(query: str) -> ResolvedLocation:
    """Resolve via weatherapi, the same service that supplies the forecast.

    Its current.json returns the matched place, coordinates and IANA tz_id.
    """
    response = requests.get(
        f"{WEATHERAPI_URL}/current.json",
        params={"key": get_env("WEATHER_API_KEY", required=True), "q": query},
        timeout=10,
    )
    if response.status_code == 400:  # weatherapi: "No matching location found."
        raise LocationNotFound(query)
    response.raise_for_status()
    loc = response.json()["location"]
    name = ", ".join(part for part in (loc.get("name"), loc.get("region"), loc.get("country")) if part)
    return ResolvedLocation(name=name, latitude=loc["lat"], longitude=loc["lon"], timezone=loc["tz_id"])
