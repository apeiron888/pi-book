import time
import threading
from typing import Any


class CacheEntry:
    def __init__(self, key: str, value: Any, ttl_seconds: int, tags: list[str] | None = None):
        self.key = key
        self.value = value
        self.expires_at = time.monotonic() + ttl_seconds
        self.tags = tags or []
        self.created_at = time.monotonic()

    def is_expired(self) -> bool:
        return time.monotonic() >= self.expires_at

    def ttl_remaining(self) -> float:
        return max(0.0, self.expires_at - time.monotonic())


class TTLCache:
    def __init__(self, default_ttl: int = 300):
        self._store: dict[str, CacheEntry] = {}
        self._tag_index: dict[str, set[str]] = {}
        self._lock = threading.RLock()
        self._default_ttl = default_ttl

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            if entry.is_expired():
                self._evict(key)
                return None
            return entry.value

    def set(self, key: str, value: Any, ttl: int | None = None, tags: list[str] | None = None) -> None:
        with self._lock:
            ttl = ttl if ttl is not None else self._default_ttl
            tags = tags or []
            self._store[key] = CacheEntry(key, value, ttl, tags)
            for tag in tags:
                if tag not in self._tag_index:
                    self._tag_index[tag] = set()
                self._tag_index[tag].add(key)

    def delete(self, key: str) -> bool:
        with self._lock:
            return self._evict(key)

    def _evict(self, key: str) -> bool:
        entry = self._store.pop(key, None)
        if entry is None:
            return False
        for tag in entry.tags:
            if tag in self._tag_index:
                self._tag_index[tag].discard(key)
                if not self._tag_index[tag]:
                    del self._tag_index[tag]
        return True

    def invalidate_tag(self, tag: str) -> int:
        with self._lock:
            keys = self._tag_index.pop(tag, set())
            count = 0
            for key in keys:
                if self._evict(key):
                    count += 1
            return count

    def invalidate_tags(self, tags: list[str]) -> int:
        total = 0
        for tag in tags:
            total += self.invalidate_tag(tag)
        return total

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._tag_index.clear()

    def get_or_set(self, key: str, factory, ttl: int | None = None, tags: list[str] | None = None) -> Any:
        existing = self.get(key)
        if existing is not None:
            return existing
        value = factory()
        self.set(key, value, ttl, tags)
        return value

    @property
    def size(self) -> int:
        return len(self._store)

    @property
    def keys(self) -> list[str]:
        return list(self._store.keys())
