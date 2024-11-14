import uuid
from datetime import date, datetime

from pydantic import BaseModel


class LedgerEntryCreate(BaseModel):
    transaction_id: uuid.UUID
    account_id: uuid.UUID
    entry_type: str
    amount: int
    period_id: uuid.UUID


class TrialBalance(BaseModel):
    total_debits: int
    total_credits: int
    balanced: bool


class PeriodSummary(BaseModel):
    period_id: uuid.UUID
    label: str
    start_date: date
    end_date: date
    is_closed: bool
    entry_count: int = 0
