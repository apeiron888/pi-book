import threading
from datetime import datetime, timezone, timedelta
from typing import Any
from collections import defaultdict


class NotificationBatcher:
    def __init__(self, window_minutes: int = 5):
        self._window = timedelta(minutes=window_minutes)
        self._batches: dict[str, list[dict]] = defaultdict(list)
        self._timers: dict[str, datetime] = {}
        self._lock = threading.Lock()
        self._flush_callback = None

    def set_flush_callback(self, callback) -> None:
        self._flush_callback = callback

    def add(self, user_id: str, notification: dict) -> None:
        with self._lock:
            key = f"batch:{user_id}"
            self._batches[key].append(notification)
            if key not in self._timers:
                self._timers[key] = datetime.now(timezone.utc)

    def flush(self, user_id: str) -> list[dict]:
        with self._lock:
            key = f"batch:{user_id}"
            batch = self._batches.pop(key, [])
            self._timers.pop(key, None)
        if batch and self._flush_callback:
            self._flush_callback(user_id, batch)
        return batch

    def flush_all(self) -> dict[str, list[dict]]:
        with self._lock:
            batches = dict(self._batches)
            self._batches.clear()
            self._timers.clear()
        for user_id, batch in batches.items():
            uid = user_id.replace("batch:", "")
            if self._flush_callback:
                self._flush_callback(uid, batch)
        return batches

    def get_pending_count(self, user_id: str | None = None) -> int:
        if user_id:
            key = f"batch:{user_id}"
            return len(self._batches.get(key, []))
        return sum(len(v) for v in self._batches.values())

    @property
    def batch_count(self) -> int:
        return len(self._batches)
