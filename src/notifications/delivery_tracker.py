from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class DeliveryStatus(str, Enum):
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    BOUNCED = "bounced"
    PENDING = "pending"


@dataclass
class DeliveryRecord:
    notification_id: str
    channel: str
    recipient: str
    status: DeliveryStatus
    attempted_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    delivered_at: datetime | None = None
    error: str | None = None
    retry_count: int = 0


class DeliveryTracker:
    def __init__(self):
        self._records: list[DeliveryRecord] = []

    def record_sent(self, notification_id: str, channel: str, recipient: str) -> DeliveryRecord:
        record = DeliveryRecord(
            notification_id=notification_id,
            channel=channel,
            recipient=recipient,
            status=DeliveryStatus.SENT,
        )
        self._records.append(record)
        return record

    def record_delivery(self, notification_id: str) -> bool:
        for record in self._records:
            if record.notification_id == notification_id and record.status == DeliveryStatus.SENT:
                record.status = DeliveryStatus.DELIVERED
                record.delivered_at = datetime.now(timezone.utc)
                return True
        return False

    def record_failure(self, notification_id: str, error: str) -> bool:
        for record in self._records:
            if record.notification_id == notification_id and record.status in (DeliveryStatus.SENT, DeliveryStatus.FAILED):
                record.status = DeliveryStatus.FAILED
                record.error = error
                record.retry_count += 1
                return True
        return False

    def record_bounce(self, notification_id: str) -> bool:
        for record in self._records:
            if record.notification_id == notification_id:
                record.status = DeliveryStatus.BOUNCED
                return True
        return False

    def get_status(self, notification_id: str) -> DeliveryStatus | None:
        for record in reversed(self._records):
            if record.notification_id == notification_id:
                return record.status
        return None

    def get_failures(self) -> list[DeliveryRecord]:
        return [r for r in self._records if r.status == DeliveryStatus.FAILED]

    def count_by_status(self, status: DeliveryStatus) -> int:
        return len([r for r in self._records if r.status == status])
