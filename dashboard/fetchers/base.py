import os
from datetime import datetime, timedelta, timezone


def get_env(name: str, default=None, required: bool = False):
    value = os.getenv(name, default)
    if required and not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


class BaseFetcher:
    """Shared fetcher functionality for all API fetchers."""

    REQUEST_TIMEOUT = 20

    def get_env(self, name: str, default=None, required: bool = False):
        return get_env(name, default, required)

    @staticmethod
    def now_utc() -> datetime:
        return datetime.now(timezone.utc)

    @classmethod
    def expires_at(cls, minutes: int) -> datetime:
        return cls.now_utc() + timedelta(minutes=minutes)
