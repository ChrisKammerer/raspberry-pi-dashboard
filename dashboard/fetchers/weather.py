import time

import requests

from dashboard.cache import upsert_cache
from dashboard.fetchers.base import BaseFetcher
from dashboard.models import weather_cache_key


class WeatherFetcher(BaseFetcher):
    BASE_URL = "https://api.weatherapi.com/v1"
    CACHE_TTL_MINUTES = 30

    def __init__(self) -> None:
        self.api_key = self.get_env("WEATHER_API_KEY", required=True)

    def update_location(self, lat: float, lon: float) -> None:
        """Fetch current + next-3-hours weather for one location into the cache."""
        response = requests.get(
            f"{self.BASE_URL}/forecast.json",
            params={"key": self.api_key, "q": f"{lat},{lon}", "days": 2},
            timeout=self.REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        forecast = response.json()

        data = {
            "current": self.parse_current(forecast["current"]),
            "hourly": self.parse_next_hours(forecast, count=3),
        }
        upsert_cache(
            weather_cache_key(lat, lon), data, self.now_utc(), self.expires_at(self.CACHE_TTL_MINUTES)
        )

    @staticmethod
    def parse_current(current: dict) -> dict:
        return {
            "temp": current["temp_f"],
            "condition": current["condition"]["text"],
            "icon": current["condition"]["icon"],
            "code": current["condition"]["code"],
            "wind_speed": current["wind_mph"],
            "humidity": current["humidity"],
            "precipitation": current["precip_in"],
        }

    @staticmethod
    def parse_next_hours(forecast: dict, count: int) -> list[dict]:
        # Use both days so late-evening fetches still get `count` hours.
        hours = [hour for day in forecast["forecast"]["forecastday"] for hour in day["hour"]]
        now = time.time()
        upcoming = [hour for hour in hours if hour["time_epoch"] > now][:count]
        return [
            {
                "time": hour["time"],
                "condition": hour["condition"]["text"],
                "icon": hour["condition"]["icon"],
                "code": hour["condition"]["code"],
                "temp": hour["temp_f"],
                "precipitation": hour["precip_in"],
            }
            for hour in upcoming
        ]
