from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any


@dataclass
class Event:
    event_type: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "timestamp": self.timestamp.isoformat(),
            "data": self.data,
        }


class TransactionCreated(Event):
    def __init__(self, transaction_id: str, account_id: str, amount: int, entry_type: str, **kwargs):
        super().__init__(
            event_type="transaction.created",
            data={
                "transaction_id": transaction_id,
                "account_id": account_id,
                "amount": amount,
                "entry_type": entry_type,
                **kwargs,
            },
        )


class TransactionVoided(Event):
    def __init__(self, transaction_id: str, reason: str, **kwargs):
        super().__init__(
            event_type="transaction.voided",
            data={"transaction_id": transaction_id, "reason": reason, **kwargs},
        )


class AccountCreated(Event):
    def __init__(self, account_id: str, account_code: str, account_type: str, **kwargs):
        super().__init__(
            event_type="account.created",
            data={
                "account_id": account_id,
                "account_code": account_code,
                "account_type": account_type,
                **kwargs,
            },
        )


class AccountClosed(Event):
    def __init__(self, account_id: str, **kwargs):
        super().__init__(
            event_type="account.closed",
            data={"account_id": account_id, **kwargs},
        )


class BudgetExceeded(Event):
    def __init__(self, budget_id: str, account_id: str, utilized: int, budget_amount: int, **kwargs):
        super().__init__(
            event_type="budget.exceeded",
            data={
                "budget_id": budget_id,
                "account_id": account_id,
                "utilized": utilized,
                "budget_amount": budget_amount,
                **kwargs,
            },
        )


class PeriodClosed(Event):
    def __init__(self, period_id: str, label: str, **kwargs):
        super().__init__(
            event_type="period.closed",
            data={"period_id": period_id, "label": label, **kwargs},
        )


class ReportGenerated(Event):
    def __init__(self, report_type: str, tenant_id: str, **kwargs):
        super().__init__(
            event_type="report.generated",
            data={"report_type": report_type, "tenant_id": tenant_id, **kwargs},
        )


EVENT_TYPE_MAP = {
    "transaction.created": TransactionCreated,
    "transaction.voided": TransactionVoided,
    "account.created": AccountCreated,
    "account.closed": AccountClosed,
    "budget.exceeded": BudgetExceeded,
    "period.closed": PeriodClosed,
    "report.generated": ReportGenerated,
}
