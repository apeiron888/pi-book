import uuid

import pytest

from src.ledger.engine import get_or_create_period, post_entry, close_period, verify_balance
from src.errors.base import NotFoundError, ConflictError


def _fake_ids():
    return uuid.uuid4(), uuid.uuid4()


def test_get_or_create_period(db, make_tenant):
    tenant = make_tenant()
    period = get_or_create_period(tenant.id, "2024-Q1", db)
    assert period.label == "2024-Q1"
    assert period.is_closed is False


def test_post_entry(db, make_tenant):
    tenant = make_tenant()
    period = get_or_create_period(tenant.id, "2024-Q2", db)
    tx_id, acct_id = _fake_ids()

    entry = post_entry(
        tx_id=tx_id,
        account_id=acct_id,
        amount=100000,
        entry_type="debit",
        period_id=period.id,
        tenant_id=tenant.id,
        db=db,
    )
    assert entry.entry_type == "debit"
    assert entry.amount == 100000


def test_post_entry_to_closed_period_fails(db, make_tenant):
    tenant = make_tenant()
    period = get_or_create_period(tenant.id, "2024-Q3", db)

    close_period(period.id, tenant.id, db)

    # INTENTIONAL BUG (Task 11): post_entry uses cached is_closed, may not see updated value
    tx_id, acct_id = _fake_ids()
    with pytest.raises(ConflictError):
        post_entry(
            tx_id=tx_id,
            account_id=acct_id,
            amount=50000,
            entry_type="credit",
            period_id=period.id,
            tenant_id=tenant.id,
            db=db,
        )


def test_close_period(db, make_tenant):
    tenant = make_tenant()
    period = get_or_create_period(tenant.id, "2024-Q4", db)

    closed = close_period(period.id, tenant.id, db)
    assert closed.is_closed is True
    assert closed.closed_at is not None


def test_close_period_twice_409(db, make_tenant):
    tenant = make_tenant()
    period = get_or_create_period(tenant.id, "2025-Q1", db)
    close_period(period.id, tenant.id, db)
    with pytest.raises(ConflictError):
        close_period(period.id, tenant.id, db)


def test_verify_balanced_period(db, make_tenant):
    tenant = make_tenant()
    period = get_or_create_period(tenant.id, "2025-Q2", db)
    tx_id, acct_id = _fake_ids()

    post_entry(tx_id=tx_id, account_id=acct_id, amount=1000, entry_type="debit", period_id=period.id, tenant_id=tenant.id, db=db)
    post_entry(tx_id=tx_id, account_id=acct_id, amount=1000, entry_type="credit", period_id=period.id, tenant_id=tenant.id, db=db)

    assert verify_balance(period.id, db) is True


def test_verify_unbalanced_period(db, make_tenant):
    tenant = make_tenant()
    period = get_or_create_period(tenant.id, "2025-Q3", db)
    tx_id, acct_id = _fake_ids()

    post_entry(tx_id=tx_id, account_id=acct_id, amount=2000, entry_type="debit", period_id=period.id, tenant_id=tenant.id, db=db)
    post_entry(tx_id=tx_id, account_id=acct_id, amount=1000, entry_type="credit", period_id=period.id, tenant_id=tenant.id, db=db)

    assert verify_balance(period.id, db) is False
