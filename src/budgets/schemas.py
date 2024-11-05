import uuid
from datetime import date
from pydantic import BaseModel, Field, field_validator


class BudgetCreate(BaseModel):
    account_id: uuid.UUID
    name: str
    period_start: date
    period_end: date
    amount: float = Field(..., gt=0)
    alert_threshold: int | None = Field(default=80, ge=0, le=100)

    @field_validator("account_id", mode="before")
    @classmethod
    def coerce_account_id(cls, v):
        if isinstance(v, str):
            return uuid.UUID(v)
        return v


class BudgetUpdate(BaseModel):
    name: str | None = None
    amount: float | None = Field(default=None, gt=0)
    alert_threshold: int | None = Field(default=None, ge=0, le=100)


class BudgetResponse(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    account_id: uuid.UUID
    name: str
    period_start: date
    period_end: date
    amount: int
    alert_threshold: int
    utilized: int = 0
    utilization_pct: float = 0.0


class UtilizationReport(BaseModel):
    budget_id: uuid.UUID
    budget_amount: int
    utilized: int
    utilization_pct: float
