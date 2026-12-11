"""Central configuration, read from environment variables.

In production (the LXC) systemd injects these via EnvironmentFile=.
For local development, a `.env.{APP_ENV}` file (default `.env.dev`) in the
working directory is loaded as a fallback; real env vars always win.
"""

import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv(f".env.{os.getenv('APP_ENV', 'dev')}")


def get_env(name: str, default=None, required: bool = False):
    value = os.getenv(name, default)
    if required and value is None:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


DB_PATH = get_env("DASHBOARD_DB_PATH", "database.db")
TIMEZONE = ZoneInfo(get_env("DASHBOARD_TIMEZONE", "America/Chicago"))

WEATHER_LAT = get_env("WEATHER_LAT")
WEATHER_LON = get_env("WEATHER_LON")

GOOGLE_TOKEN_PATH = Path(get_env("GOOGLE_TOKEN_PATH", "token.pickle"))

# Rendering
OUTPUT_DIR = Path(get_env("DASHBOARD_OUTPUT_DIR", "out"))
DISPLAY_WIDTH = int(get_env("DISPLAY_WIDTH", "800"))
DISPLAY_HEIGHT = int(get_env("DISPLAY_HEIGHT", "480"))
FONT_PATH = get_env("DASHBOARD_FONT")  # optional override; see render.fonts
