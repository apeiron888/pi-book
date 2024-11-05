import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, BigInteger, Integer, Date, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID

from src.database import Base


class Budget(Base):
    __tablename__ = "budgets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False)
    name = Column(String(255), nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    amount = Column(BigInteger, nullable=False)
    alert_threshold = Column(Integer, default=80)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
