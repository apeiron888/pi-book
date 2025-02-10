import time
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

from src.jobs.job_queue import InMemoryJobQueue, Priority


@dataclass
class ScheduledJob:
    name: str
    cron_expression: str
    payload: dict
    priority: Priority = Priority.NORMAL
    enabled: bool = True
    last_run: datetime | None = None
    next_run: datetime | None = None


class Scheduler:
    def __init__(self, queue: InMemoryJobQueue):
        self._queue = queue
        self._jobs: list[ScheduledJob] = []
        self._running = False
        self._thread: threading.Thread | None = None

    def register(self, name: str, cron: str, payload: dict, priority: Priority = Priority.NORMAL) -> ScheduledJob:
        job = ScheduledJob(
            name=name,
            cron_expression=cron,
            payload=payload,
            priority=priority,
        )
        self._jobs.append(job)
        return job

    def start(self, interval: float = 60.0) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, args=(interval,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _run_loop(self, interval: float) -> None:
        while self._running:
            self._check_schedule()
            time.sleep(interval)

    def _check_schedule(self) -> None:
        for scheduled in self._jobs:
            if not scheduled.enabled:
                continue
            now = datetime.now(timezone.utc)
            if self._should_run(scheduled, now):
                self._queue.enqueue(
                    name=scheduled.name,
                    payload=scheduled.payload,
                    priority=scheduled.priority,
                )
                scheduled.last_run = now

    def _should_run(self, scheduled: ScheduledJob, now: datetime) -> bool:
        if scheduled.last_run is None:
            return True
        parts = scheduled.cron_expression.split()
        if len(parts) != 5:
            return False
        minute_str = parts[0]
        elapsed = (now - scheduled.last_run).total_seconds()
        if minute_str.isdigit():
            return elapsed >= int(minute_str) * 60
        return elapsed >= 3600
