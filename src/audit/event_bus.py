import threading
from dataclasses import dataclass, field
from typing import Callable, Any

from src.audit.event_types import Event


EventHandler = Callable[[Event], None]


@dataclass
class Subscription:
    handler: EventHandler
    priority: int = 0
    async_: bool = False


class EventBus:
    def __init__(self):
        self._subscriptions: dict[str, list[Subscription]] = {}
        self._lock = threading.RLock()
        self._dead_letters: list[dict] = []

    def subscribe(self, event_type: str, handler: EventHandler, priority: int = 0, async_: bool = False) -> None:
        with self._lock:
            if event_type not in self._subscriptions:
                self._subscriptions[event_type] = []
            self._subscriptions[event_type].append(Subscription(handler=handler, priority=priority, async_=async_))
            self._subscriptions[event_type].sort(key=lambda s: s.priority)

    def subscribe_all(self, handler: EventHandler, priority: int = 0) -> None:
        with self._lock:
            if "*" not in self._subscriptions:
                self._subscriptions["*"] = []
            self._subscriptions["*"].append(Subscription(handler=handler, priority=priority))

    def emit(self, event: Event) -> None:
        handlers = []
        with self._lock:
            handlers.extend(self._subscriptions.get(event.event_type, []))
            handlers.extend(self._subscriptions.get("*", []))

        for sub in sorted(handlers, key=lambda s: s.priority):
            try:
                if sub.async_:
                    thread = threading.Thread(target=sub.handler, args=(event,), daemon=True)
                    thread.start()
                else:
                    sub.handler(event)
            except Exception as exc:
                self._dead_letters.append({
                    "event_type": event.event_type,
                    "handler": str(sub.handler),
                    "error": str(exc),
                })

    def unsubscribe(self, event_type: str, handler: EventHandler) -> bool:
        with self._lock:
            subs = self._subscriptions.get(event_type, [])
            before = len(subs)
            self._subscriptions[event_type] = [s for s in subs if s.handler != handler]
            return len(self._subscriptions[event_type]) < before

    @property
    def dead_letters(self) -> list[dict]:
        return list(self._dead_letters)

    def clear_dead_letters(self) -> None:
        self._dead_letters.clear()


EVENT_BUS = EventBus()
