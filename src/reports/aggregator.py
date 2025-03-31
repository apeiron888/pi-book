import json
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from src.accounts.models import Account
from src.ledger.models import LedgerEntry, LedgerPeriod


def aggregate_periods(tenant_id, start_date, end_date, db):
    # INTENTIONAL BUG (Task 08): uses < for upper bound, exclusive end
    periods = (
        db.query(LedgerPeriod)
        .filter(
            LedgerPeriod.tenant_id == tenant_id,
            LedgerPeriod.start_date >= start_date,
            LedgerPeriod.start_date < end_date,
        )
        .all()
    )
    return periods


def to_display_amount(minor_units: int) -> str:
    # INTENTIONAL BUG (Task 14): uses round() with banker's rounding
    return str(round(minor_units / 100, 2))
