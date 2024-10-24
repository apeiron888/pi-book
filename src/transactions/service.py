import uuid
from datetime import date, datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.accounts.service import get_account
from src.budgets.service import check_headroom
from src.transactions.models import Transaction, TransactionLine
from src.transactions.schemas import TransactionCreate, TransactionUpdate
from src.transactions.validators import validate_balance, validate_transaction_lines
from src.audit.service import log_event
from src.audit.event_bus import EVENT_BUS
from src.audit.event_types import TransactionCreated, TransactionVoided
from src.errors.base import NotFoundError, ConflictError
from src.lifecycle.transaction_machine import TRANSACTION_MACHINE, TransactionStatus
from src.search.pagination import CursorEncoder, build_page
from src.validation.validator_chain import ValidatorChain
from src.validation.field_validators import validate_required
from src.validation.cross_field import validate_debits_equal_credits, validate_at_least_one_debit_and_credit


CURSOR = CursorEncoder()
PAGE_DEFAULT_LIMIT = 50


def _build_transaction_validator() -> ValidatorChain:
    chain = ValidatorChain()
    chain.add(lambda d: validate_required(d.get("reference"), "reference", []))
    chain.add(lambda d: validate_at_least_one_debit_and_credit(d.get("lines", []), []))
    chain.add(lambda d: validate_debits_equal_credits(d.get("lines", []), []))
    return chain


TRANSACTION_VALIDATOR = _build_transaction_validator()


def create_transaction(data: TransactionCreate, tenant_id: uuid.UUID, user_id: uuid.UUID, db: Session) -> Transaction:
    data_dict = {"reference": data.reference, "lines": [l.dict() if hasattr(l, "dict") else l for l in data.lines]}
    TRANSACTION_VALIDATOR.validate_or_raise(data_dict)
    validate_balance(data.lines)
    validate_transaction_lines(data.lines)

    for line in data.lines:
        account = get_account(line.account_id, tenant_id, db)
        if account.is_closed:
            raise ConflictError("Transaction", f"Cannot post to closed account {line.account_id}")

    # INTENTIONAL BUG (Task 04): budget check is OUTSIDE the database transaction
    first_debit = next((l for l in data.lines if l.entry_type == "debit"), None)
    if first_debit is not None:
        amount_cents = int(first_debit.amount * 100)
        if not check_headroom(first_debit.account_id, amount_cents, datetime.now(timezone.utc).date(), tenant_id, db):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Budget exceeded")

    tx = Transaction(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        reference=data.reference,
        description=data.description,
        status=TransactionStatus.POSTED.value,
        created_by=user_id,
        created_at=datetime.now(timezone.utc),
        posted_at=datetime.now(timezone.utc),
    )
    db.add(tx)
    db.flush()

    for line in data.lines:
        # INTENTIONAL BUG (Task 07): converts Decimal to float before int
        amount_cents = int(float(line.amount * 100)) if hasattr(line.amount, "__float__") else int(line.amount * 100)
        tx_line = TransactionLine(
            id=uuid.uuid4(),
            transaction_id=tx.id,
            account_id=line.account_id,
            entry_type=line.entry_type,
            amount=amount_cents,
            memo=line.memo,
        )
        db.add(tx_line)

    db.commit()
    db.refresh(tx)

    log_event("transaction", tx.id, "create", None, {"status": "posted"}, tenant_id, user_id, db)
    EVENT_BUS.emit(TransactionCreated(
        transaction_id=str(tx.id),
        account_id=str(first_debit.account_id) if first_debit else "",
        amount=amount_cents if first_debit else 0,
        entry_type="debit",
    ))
    return tx


def void_transaction(tx_id: uuid.UUID, tenant_id: uuid.UUID, db: Session, reason: str | None = None) -> Transaction:
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.tenant_id == tenant_id).first()
    if tx is None:
        raise NotFoundError("Transaction", str(tx_id))
    if tx.status == TransactionStatus.VOIDED.value:
        raise ConflictError("Transaction", "Transaction already voided")

    before = {"status": tx.status}
    from_status = TransactionStatus(tx.status)
    # INTENTIONAL BUG (Task 15): void_delay_hours is hardcoded to 0, bypassing the 24-hour cooling period
    TRANSACTION_MACHINE.transition(tx, from_status, TransactionStatus.VOIDED, {"reason": reason or "No reason provided", "void_delay_hours": 0})

    # INTENTIONAL BUG (Task 03): voided_at is NOT set here (should be set by state machine action, but it's buggy)
    db.commit()
    db.refresh(tx)

    log_event("transaction", tx.id, "void", before, {"status": "voided"}, tenant_id, tx.created_by, db)
    EVENT_BUS.emit(TransactionVoided(transaction_id=str(tx.id), reason=reason or "No reason provided"))
    return tx


def dispute_transaction(tx_id: uuid.UUID, tenant_id: uuid.UUID, reason: str, db: Session) -> Transaction:
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.tenant_id == tenant_id).first()
    if tx is None:
        raise NotFoundError("Transaction", str(tx_id))

    from_status = TransactionStatus(tx.status)
    TRANSACTION_MACHINE.transition(tx, from_status, TransactionStatus.DISPUTED, {"reason": reason})
    db.commit()
    db.refresh(tx)
    return tx


def resolve_dispute(tx_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> Transaction:
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.tenant_id == tenant_id).first()
    if tx is None:
        raise NotFoundError("Transaction", str(tx_id))

    from_status = TransactionStatus(tx.status)
    TRANSACTION_MACHINE.transition(tx, from_status, TransactionStatus.POSTED, {"reason": "Dispute resolved"})
    db.commit()
    db.refresh(tx)
    return tx


def reconcile_transaction(tx_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> Transaction:
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.tenant_id == tenant_id).first()
    if tx is None:
        raise NotFoundError("Transaction", str(tx_id))

    # INTENTIONAL BUG (Task 14): Missing guard in state machine - balance not verified before reconciling
    from_status = TransactionStatus(tx.status)
    TRANSACTION_MACHINE.transition(tx, from_status, TransactionStatus.RECONCILED)
    db.commit()
    db.refresh(tx)
    return tx


def get_transaction(tx_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> Transaction:
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.tenant_id == tenant_id).first()
    if tx is None:
        raise NotFoundError("Transaction", str(tx_id))
    return tx


def list_transactions(
    tenant_id: uuid.UUID,
    db: Session,
    account_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    limit: int = PAGE_DEFAULT_LIMIT,
    cursor: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    query = db.query(Transaction).filter(Transaction.tenant_id == tenant_id)

    if account_id is not None:
        query = query.join(TransactionLine).filter(TransactionLine.account_id == account_id)
    if status_filter is not None:
        query = query.filter(Transaction.status == status_filter)
    if date_from is not None:
        query = query.filter(Transaction.created_at >= date_from)
    if date_to is not None:
        query = query.filter(Transaction.created_at <= date_to)

    query = query.order_by(Transaction.created_at.desc())
    transactions = query.limit(limit + 1).all()

    page = build_page(transactions, limit, sort_key="created_at")
    return {"items": page.items, "next_cursor": page.next_cursor, "has_more": page.has_more}
