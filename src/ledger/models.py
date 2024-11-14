import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Column, String, BigInteger, Boolean, Date, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Session, relationship

from src.database import Base


class LedgerPeriod(Base):
    __tablename__ = "ledger_periods"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    label = Column(String(20), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    is_closed = Column(Boolean, default=False)
    closed_at = Column(DateTime(timezone=True), nullable=True)

    @property
    def days_remaining(self) -> int:
        if self.is_closed and self.closed_at is not None:
            return 0
        today = date.today()
        if today > self.end_date:
            return -1
        delta = self.end_date - today
        return delta.days

    @property
    def is_current(self) -> bool:
        if self.is_closed:
            return False
        today = date.today()
        return self.start_date <= today <= self.end_date

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "tenant_id": str(self.tenant_id),
            "label": self.label,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "is_closed": self.is_closed,
            "closed_at": self.closed_at.isoformat() if self.closed_at else None,
            "days_remaining": self.days_remaining,
            "is_current": self.is_current,
        }


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    transaction_id = Column(UUID(as_uuid=True), ForeignKey("transactions.id"), nullable=False)
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False)
    period_id = Column(UUID(as_uuid=True), ForeignKey("ledger_periods.id"), nullable=False)
    entry_type = Column(String(6), nullable=False)
    amount = Column(BigInteger, nullable=False)
    posted_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    account = relationship("src.accounts.models.Account", lazy="joined")
    period = relationship("LedgerPeriod", lazy="joined")

    @property
    def account_name(self) -> str | None:
        if self.account is not None:
            return self.account.name
        return None

    def to_dict(self) -> dict:
        base = {
            "id": str(self.id),
            "tenant_id": str(self.tenant_id),
            "transaction_id": str(self.transaction_id),
            "account_id": str(self.account_id),
            "period_id": str(self.period_id),
            "entry_type": self.entry_type,
            "amount": self.amount,
            "posted_at": self.posted_at.isoformat() if self.posted_at else None,
            "account_name": self.account_name,
        }
        if self.period is not None:
            base["period_label"] = self.period.label
            base["period_start"] = self.period.start_date.isoformat() if self.period.start_date else None
            base["period_end"] = self.period.end_date.isoformat() if self.period.end_date else None
        return base
