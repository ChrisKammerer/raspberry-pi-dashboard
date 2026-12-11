from datetime import datetime

from dashboard.models import CacheEntry


def upsert_cache(key: str, data, updated_at: datetime, expires_at: datetime | None = None) -> None:
    CacheEntry.objects.update_or_create(
        key=key, defaults={"data": data, "updated_at": updated_at, "expires_at": expires_at}
    )


def get_cache(key: str | None) -> CacheEntry | None:
    if key is None:
        return None
    return CacheEntry.objects.filter(key=key).first()
