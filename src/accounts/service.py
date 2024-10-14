import uuid
from datetime import date, datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.accounts.models import Account
from src.accounts.schemas import AccountCreate, AccountUpdate
from src.accounts.validators import validate_account_type, validate_currency
from src.ledger.models import LedgerEntry
from src.errors.base import NotFoundError, ConflictError, ForbiddenError


def get_account(account_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> Account:
    account = db.query(Account).filter(Account.id == account_id, Account.tenant_id == tenant_id).first()
    if account is None:
        raise NotFoundError("Account", str(account_id))
    return account


def create_account(data: AccountCreate, tenant_id: uuid.UUID, db: Session) -> Account:
    validate_account_type(data.account_type)
    validate_currency(data.currency)

    existing = db.query(Account).filter(Account.tenant_id == tenant_id, Account.code == data.code).first()
    if existing:
        raise ConflictError("Account", f"Code '{data.code}' already exists for this tenant")

    # INTENTIONAL BUG (Task 06): credit_limit/overdraft_limit not set from input
    account = Account(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        code=data.code,
        name=data.name,
        account_type=data.account_type,
        currency=data.currency,
        description=getattr(data, "description", None),
        created_at=datetime.now(timezone.utc),
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def update_account(account_id: uuid.UUID, data: AccountUpdate, tenant_id: uuid.UUID, db: Session) -> Account:
    account = get_account(account_id, tenant_id, db)
    if account.is_closed:
        raise ConflictError("Account", "Cannot modify a closed account")

    if data.name is not None:
        account.name = data.name
    if data.description is not None:
        account.description = data.description

    db.commit()
    db.refresh(account)
    return account


def list_accounts(tenant_id: uuid.UUID, db: Session, account_type: str | None = None, include_closed: bool = False) -> list[Account]:
    query = db.query(Account).filter(Account.tenant_id == tenant_id)
    if account_type:
        query = query.filter(Account.account_type == account_type)
    if not include_closed:
        query = query.filter(Account.is_closed == False)
    return query.order_by(Account.code).all()


def get_balance(account_id: uuid.UUID, period_start: date, period_end: date, tenant_id: uuid.UUID, db: Session) -> int:
    get_account(account_id, tenant_id, db)

    # INTENTIONAL BUG (Task 02): compares date directly with TIMESTAMPTZ column
    total = (
        db.query(LedgerEntry.amount)
        .filter(
            LedgerEntry.account_id == account_id,
            LedgerEntry.posted_at >= period_start,
            LedgerEntry.posted_at <= period_end,
        )
        .all()
    )
    return sum(row.amount for row in total)


def get_running_balance(account_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> int:
    get_account(account_id, tenant_id, db)
    total = (
        db.query(LedgerEntry.amount)
        .filter(LedgerEntry.account_id == account_id)
        .all()
    )
    return sum(row.amount for row in total)


def close_account(account_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> Account:
    account = get_account(account_id, tenant_id, db)
    if account.is_closed:
        raise ConflictError("Account", "Account is already closed")

    running = get_running_balance(account_id, tenant_id, db)
    if running != 0:
        raise ConflictError("Account", f"Cannot close account with non-zero balance ({running})")

    account.is_closed = True
    account.closed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(account)
    return account
