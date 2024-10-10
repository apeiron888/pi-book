import uuid
from pydantic import BaseModel, Field
from typing import Any
from datetime import datetime


class AccountCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=20)
    name: str = Field(..., min_length=1, max_length=255)
    account_type: str = Field(..., pattern=r"^(asset|liability|equity|income|expense)$")
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    description: str | None = None


class AccountUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


class BalanceSummary(BaseModel):
    account_id: uuid.UUID
    balance: int
    currency: str = "USD"


class AccountResponse(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    code: str
    name: str
    account_type: str
    currency: str
    is_closed: bool
    closed_at: datetime | None = None
    created_at: datetime | None = None
    description: str | None = None
