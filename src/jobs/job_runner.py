import time
import threading
from typing import Callable
from datetime import datetime, timezone

from src.jobs.job_queue import InMemoryJobQueue, Job
from src.jobs.retry_policy import RetryPolicy, DEFAULT_POLICY, RetryExhaustedError
from src.jobs.dead_letter import DeadLetterStore


JobHandler = Callable[[Job], None]


class JobRunner:
    def __init__(self, queue: InMemoryJobQueue, dead_letter: DeadLetterStore | None = None):
        self._queue = queue
        self._dead_letter = dead_letter or DeadLetterStore()
        self._handlers: dict[str, JobHandler] = {}
        self._running = False
        self._thread: threading.Thread | None = None
        self._retry_policy = DEFAULT_POLICY

    def register_handler(self, job_type: str, handler: JobHandler) -> None:
        self._handlers[job_type] = handler

    def set_retry_policy(self, policy: RetryPolicy) -> None:
        self._retry_policy = policy

    def start(self, interval: float = 0.5) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, args=(interval,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _run_loop(self, interval: float) -> None:
        while self._running:
            self._process_next()
            time.sleep(interval)

    def _process_next(self) -> None:
        job = self._queue.dequeue()
        if job is None:
            return

        handler = self._handlers.get(job.name)
        if handler is None:
            self._queue.fail(job.id, f"No handler registered for job type: {job.name}")
            return

        try:
            handler(job)
            self._queue.complete(job.id)
        except Exception as exc:
            error_msg = str(exc)
            if self._retry_policy.should_retry(job.attempt, exc):
                self._queue.retry(job.id)
                delay = self._retry_policy.get_delay(job.attempt)
                time.sleep(delay)
                self._queue.enqueue(
                    name=job.name,
                    payload=job.payload,
                    depends_on=job.depends_on,
                    max_attempts=job.max_attempts,
                )
            elif job.attempt >= job.max_attempts - 1:
                self._dead_letter.store(job.id, job.name, job.payload, error_msg, job.attempt)
                self._queue.fail(job.id, error_msg)
            else:
                self._queue.fail(job.id, error_msg)

    def run_sync(self, job: Job) -> None:
        handler = self._handlers.get(job.name)
        if handler is None:
            raise ValueError(f"No handler registered for job type: {job.name}")
        try:
            handler(job)
            self._queue.complete(job.id)
        except Exception as exc:
            self._queue.fail(job.id, str(exc))
            raise
