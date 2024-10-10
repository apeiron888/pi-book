import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey, UniqueConstraint, BigInteger
from sqlalchemy.dialects.postgresql import UUID

from src.database import Base


class Account(Base):
    __tablename__ = "accounts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    code = Column(String(20), nullable=False)
    name = Column(String(255), nullable=False)
    account_type = Column(String(30), nullable=False)
    currency = Column(String(3), nullable=False, default="USD")
    is_closed = Column(Boolean, default=False)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    credit_limit = Column(BigInteger, default=0)
    overdraft_limit = Column(BigInteger, default=0)
    allow_overdraft = Column(Boolean, default=False)
    description = Column(String(500), nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_accounts_tenant_code"),
    )

    @property
    def balance_fields(self) -> list[str]:
        return ["posted_balance", "pending_balance", "reserved_balance", "available_balance"]

    @property
    def is_asset_or_expense(self) -> bool:
        return self.account_type in ("asset", "expense")

    @property
    def is_liability_or_income(self) -> bool:
        return self.account_type in ("liability", "income", "equity")

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "tenant_id": str(self.tenant_id),
            "code": self.code,
            "name": self.name,
            "account_type": self.account_type,
            "currency": self.currency,
            "is_closed": self.is_closed,
            "closed_at": self.closed_at.isoformat() if self.closed_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "credit_limit": self.credit_limit,
            "overdraft_limit": self.overdraft_limit,
            "allow_overdraft": self.allow_overdraft,
            "description": self.description,
        }
