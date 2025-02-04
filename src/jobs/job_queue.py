import uuid
import threading
from enum import IntEnum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable


class Priority(IntEnum):
    HIGH = 0
    NORMAL = 1
    LOW = 2


@dataclass
class Job:
    id: str
    name: str
    payload: dict
    priority: Priority
    status: str = "queued"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error: str | None = None
    attempt: int = 0
    max_attempts: int = 3
    timeout_seconds: int = 300
    depends_on: list[str] = field(default_factory=list)


class InMemoryJobQueue:
    def __init__(self):
        self._lock = threading.Lock()
        self._jobs: dict[str, Job] = {}
        self._queue: list[str] = []

    def enqueue(self, name: str, payload: dict, priority: Priority = Priority.NORMAL, depends_on: list[str] | None = None, max_attempts: int = 3, timeout_seconds: int = 300) -> Job:
        job = Job(
            id=str(uuid.uuid4()),
            name=name,
            payload=payload,
            priority=priority,
            max_attempts=max_attempts,
            timeout_seconds=timeout_seconds,
            depends_on=depends_on or [],
        )
        with self._lock:
            self._jobs[job.id] = job
            self._queue.append(job.id)
        return job

    def dequeue(self) -> Job | None:
        with self._lock:
            ready = [
                jid for jid in self._queue
                if self._is_ready(jid)
            ]
            if not ready:
                return None
            ready.sort(key=lambda jid: (self._jobs[jid].priority, self._jobs[jid].created_at))
            job_id = ready[0]
            self._queue.remove(job_id)
            job = self._jobs[job_id]
            job.status = "running"
            job.started_at = datetime.now(timezone.utc)
            return job

    def _is_ready(self, job_id: str) -> bool:
        job = self._jobs[job_id]
        if job.status == "cancelled":
            return False
        for dep_id in job.depends_on:
            dep = self._jobs.get(dep_id)
            if dep is None or dep.status != "completed":
                return False
        return True

    def complete(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.status = "completed"
                job.completed_at = datetime.now(timezone.utc)

    def fail(self, job_id: str, error: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.status = "failed"
                job.error = error
                job.completed_at = datetime.now(timezone.utc)

    def retry(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.attempt += 1
                job.status = "retrying"
                job.error = None

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job and job.status in ("queued", "retrying"):
                job.status = "cancelled"
                return True
            return False

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def list_by_status(self, status: str) -> list[Job]:
        return [j for j in self._jobs.values() if j.status == status]

    @property
    def pending_count(self) -> int:
        return len([j for j in self._jobs.values() if j.status == "queued"])
