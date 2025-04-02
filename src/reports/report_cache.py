from datetime import datetime, timedelta, timezone
from typing import Any, Callable


class ReportCache:
    def __init__(self):
        self._cache: dict[str, tuple[Any, datetime]] = {}

    def get(self, cache_key: str, max_age: timedelta | None = None) -> Any | None:
        entry = self._cache.get(cache_key)
        if entry is None:
            return None
        value, cached_at = entry
        if max_age and datetime.now(timezone.utc) - cached_at > max_age:
            del self._cache[cache_key]
            return None
        return value

    def set(self, cache_key: str, value: Any) -> None:
        self._cache[cache_key] = (value, datetime.now(timezone.utc))

    def invalidate(self, cache_key: str) -> bool:
        return self._cache.pop(cache_key, None) is not None

    def invalidate_by_prefix(self, prefix: str) -> int:
        keys = [k for k in self._cache if k.startswith(prefix)]
        for k in keys:
            del self._cache[k]
        return len(keys)

    def clear(self) -> None:
        self._cache.clear()

    @property
    def size(self) -> int:
        return len(self._cache)

    def get_or_compute(self, cache_key: str, factory: Callable, max_age: timedelta | None = None) -> Any:
        cached = self.get(cache_key, max_age)
        if cached is not None:
            return cached
        value = factory()
        self.set(cache_key, value)
        return value


REPORT_CACHE = ReportCache()
