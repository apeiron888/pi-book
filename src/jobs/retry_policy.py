import random
from dataclasses import dataclass, field


@dataclass
class RetryPolicy:
    max_attempts: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 3600.0
    multiplier: float = 2.0
    jitter: bool = True

    def get_delay(self, attempt: int) -> float:
        delay = self.base_delay_seconds * (self.multiplier ** (attempt - 1))
        delay = min(delay, self.max_delay_seconds)
        if self.jitter:
            delay = delay * (0.5 + random.random() * 0.5)
        return delay

    def is_exhausted(self, attempt: int) -> bool:
        return attempt >= self.max_attempts

    def should_retry(self, attempt: int, error: Exception) -> bool:
        if self.is_exhausted(attempt):
            return False
        if isinstance(error, (ValueError, TypeError, KeyError)):
            return False
        return True


DEFAULT_POLICY = RetryPolicy()


class RetryExhaustedError(Exception):
    def __init__(self, job_id: str, attempt: int, last_error: str):
        self.job_id = job_id
        self.attempt = attempt
        self.last_error = last_error
        super().__init__(f"Job {job_id} exhausted after {attempt} attempts: {last_error}")
