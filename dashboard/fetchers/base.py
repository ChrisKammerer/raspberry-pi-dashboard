from datetime import datetime, timezone, timedelta

from dashboard import settings
from dashboard.db import init_db


class BaseFetcher:
    """Shared fetcher functionality for all API fetchers."""

    def get_env(self, name: str, default=None, required: bool = False):
        return settings.get_env(name, default, required)

    @staticmethod
    def init_db() -> None:
        init_db()

    @staticmethod
    def now_utc() -> datetime:
        return datetime.now(timezone.utc)

    @classmethod
    def expires_at(cls, minutes: int) -> datetime:
        return cls.now_utc() + timedelta(minutes=minutes)
