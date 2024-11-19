import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.ledger.models import LedgerPeriod, LedgerEntry
from src.errors.base import NotFoundError, ConflictError
from src.audit.event_bus import EVENT_BUS
from src.audit.event_types import PeriodClosed


def get_or_create_period(tenant_id: uuid.UUID, period_label: str, db: Session) -> LedgerPeriod:
    period = db.query(LedgerPeriod).filter(
        LedgerPeriod.tenant_id == tenant_id,
        LedgerPeriod.label == period_label,
    ).first()
    if period is None:
        period = LedgerPeriod(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            label=period_label,
            start_date=datetime.now(timezone.utc).date().replace(day=1),
            end_date=datetime.now(timezone.utc).date(),
            is_closed=False,
        )
        db.add(period)
        db.commit()
        db.refresh(period)
    return period


def post_entry(
    tx_id: uuid.UUID,
    account_id: uuid.UUID,
    amount: int,
    entry_type: str,
    period_id: uuid.UUID,
    tenant_id: uuid.UUID,
    db: Session,
) -> LedgerEntry:
    period = db.query(LedgerPeriod).filter(LedgerPeriod.id == period_id).first()
    # INTENTIONAL BUG (Task 11): is_closed checked from cached object, no refresh
    if period is None:
        raise NotFoundError("LedgerPeriod", str(period_id))
    if period.is_closed:
        raise ConflictError("LedgerPeriod", "Period is closed")

    entry = LedgerEntry(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        transaction_id=tx_id,
        account_id=account_id,
        period_id=period_id,
        entry_type=entry_type,
        amount=amount,
        posted_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def close_period(period_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> LedgerPeriod:
    period = db.query(LedgerPeriod).filter(LedgerPeriod.id == period_id, LedgerPeriod.tenant_id == tenant_id).first()
    if period is None:
        raise NotFoundError("LedgerPeriod", str(period_id))
    if period.is_closed:
        raise ConflictError("LedgerPeriod", "Period already closed")

    if not verify_balance(period_id, db):
        raise ConflictError("LedgerPeriod", "Period has unbalanced entries")

    period.is_closed = True
    period.closed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(period)

    EVENT_BUS.emit(PeriodClosed(period_id=str(period_id), label=period.label))
    return period


def reopen_period(period_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> LedgerPeriod:
    period = db.query(LedgerPeriod).filter(LedgerPeriod.id == period_id, LedgerPeriod.tenant_id == tenant_id).first()
    if period is None:
        raise NotFoundError("LedgerPeriod", str(period_id))
    if not period.is_closed:
        raise ConflictError("LedgerPeriod", "Period is not closed")

    period.is_closed = False
    period.closed_at = None
    db.commit()
    db.refresh(period)
    return period


def verify_balance(period_id: uuid.UUID, db: Session) -> bool:
    debits = (
        db.query(LedgerEntry.amount)
        .filter(LedgerEntry.period_id == period_id, LedgerEntry.entry_type == "debit")
        .all()
    )
    credits = (
        db.query(LedgerEntry.amount)
        .filter(LedgerEntry.period_id == period_id, LedgerEntry.entry_type == "credit")
        .all()
    )
    total_debits = sum(row.amount for row in debits)
    total_credits = sum(row.amount for row in credits)
    return total_debits == total_credits


def list_periods(tenant_id: uuid.UUID, db: Session, include_closed: bool = False) -> list[LedgerPeriod]:
    query = db.query(LedgerPeriod).filter(LedgerPeriod.tenant_id == tenant_id)
    if not include_closed:
        query = query.filter(LedgerPeriod.is_closed == False)
    return query.order_by(LedgerPeriod.start_date.desc()).all()


def get_period_entries(period_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> list[LedgerEntry]:
    period = db.query(LedgerPeriod).filter(LedgerPeriod.id == period_id, LedgerPeriod.tenant_id == tenant_id).first()
    if period is None:
        raise NotFoundError("LedgerPeriod", str(period_id))
    return db.query(LedgerEntry).filter(LedgerEntry.period_id == period_id).all()
