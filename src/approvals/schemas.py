import uuid
from datetime import datetime

from pydantic import BaseModel


class ApprovalRequestCreate(BaseModel):
    transaction_id: uuid.UUID


class DecisionCreate(BaseModel):
    approver_id: uuid.UUID
    decision: str
    notes: str | None = None


class ApprovalStatus(BaseModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    status: str
    created_at: datetime
    resolved_at: datetime | None

    class Config:
        from_attributes = True
