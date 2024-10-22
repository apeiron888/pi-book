import uuid
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from typing import Any


class TransactionLineCreate(BaseModel):
    account_id: uuid.UUID
    entry_type: str = Field(..., pattern=r"^(debit|credit)$")
    amount: float = Field(..., gt=0)
    memo: str | None = None

    @field_validator("account_id", mode="before")
    @classmethod
    def coerce_account_id(cls, v):
        if isinstance(v, str):
            return uuid.UUID(v)
        return v


class TransactionCreate(BaseModel):
    reference: str | None = None
    description: str | None = None
    lines: list[TransactionLineCreate] = Field(..., min_length=2)


class TransactionUpdate(BaseModel):
    description: str | None = None


class TransactionLineResponse(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    entry_type: str
    amount: int
    memo: str | None = None


class TransactionResponse(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    reference: str | None = None
    description: str | None = None
    status: str
    created_by: uuid.UUID
    created_at: datetime
    posted_at: datetime | None = None
    voided_at: datetime | None = None
    lines: list[TransactionLineResponse] = []
