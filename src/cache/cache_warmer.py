import threading
from typing import Callable, Any

from src.cache.cache_store import TTLCache


class CacheWarmer:
    def __init__(self, cache: TTLCache):
        self._cache = cache
        self._warmers: list[dict] = []

    def register(self, key: str, loader: Callable[[], Any], ttl: int = 300, tags: list[str] | None = None) -> None:
        self._warmers.append({
            "key": key,
            "loader": loader,
            "ttl": ttl,
            "tags": tags or [],
        })

    def warm_all(self) -> int:
        count = 0
        for w in self._warmers:
            try:
                value = w["loader"]()
                self._cache.set(w["key"], value, w["ttl"], w["tags"])
                count += 1
            except Exception:
                pass
        return count

    def warm_async(self) -> threading.Thread:
        thread = threading.Thread(target=self.warm_all, daemon=True)
        thread.start()
        return thread
