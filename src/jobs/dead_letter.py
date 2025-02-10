from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Any


@dataclass
class DeadLetterRecord:
    job_id: str
    job_name: str
    payload: dict
    error: str
    attempt: int
    failed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class DeadLetterStore:
    def __init__(self):
        self._records: list[DeadLetterRecord] = []

    def store(self, job_id: str, job_name: str, payload: dict, error: str, attempt: int) -> None:
        record = DeadLetterRecord(
            job_id=job_id,
            job_name=job_name,
            payload=payload,
            error=error,
            attempt=attempt,
        )
        self._records.append(record)

    def list_all(self) -> list[DeadLetterRecord]:
        return list(self._records)

    def count(self) -> int:
        return len(self._records)

    def clear(self) -> None:
        self._records.clear()
