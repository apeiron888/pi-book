from decimal import Decimal

import pytest
from fastapi import status

from src.accounts.schemas import AccountCreate
from src.accounts.service import create_account
from src.approvals.models import Approver
from src.approvals.resolver import resolve_approval_chain
from src.approvals.service import create_request, process_decision, get_pending
from src.transactions.schemas import TransactionCreate, TransactionLineCreate
from src.transactions.service import create_transaction


def test_resolve_approval_chain_empty(db, make_tenant):
    tenant = make_tenant()
    chain = resolve_approval_chain(tenant.id, 100000, db)
    assert chain == []


def test_resolve_approval_chain_single(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id, role="approver")

    approver = Approver(
        id=None,
        tenant_id=tenant.id,
        user_id=user.id,
        min_amount=0,
        max_amount=1000000,
        next_approver_id=None,
        priority=1,
    )
    db.add(approver)
    db.commit()

    chain = resolve_approval_chain(tenant.id, 50000, db)
    assert len(chain) == 1
    assert chain[0].id == approver.id


def test_approval_chain_does_not_cross_tenants(db, make_tenant, make_user):
    t1 = make_tenant(slug="t1")
    t2 = make_tenant(slug="t2")
    u1 = make_user(tenant_id=t1.id, role="approver")
    u2 = make_user(tenant_id=t2.id, role="approver")

    a1 = Approver(id=None, tenant_id=t1.id, user_id=u1.id, min_amount=0, max_amount=None, next_approver_id=None, priority=1)
    db.add(a1)
    db.flush()

    a2 = Approver(id=None, tenant_id=t2.id, user_id=u2.id, min_amount=0, max_amount=None, next_approver_id=None, priority=1)
    db.add(a2)
    db.flush()

    a1.next_approver_id = a2.id
    db.commit()

    chain = resolve_approval_chain(t1.id, 100000, db)
    # INTENTIONAL BUG (Task 05): cross-tenant approver appears in chain due to missing filter
    tenant_ids_in_chain = [a.tenant_id for a in chain]
    assert len(tenant_ids_in_chain) == 2  # includes Tenant B approver (the bug!)


def test_create_approval_request(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="8000", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="9000", name="Revenue", account_type="income"), tenant.id, db)

    tx = create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("1000.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("1000.00")),
            ],
        ),
        tenant.id, user.id, db,
    )

    req = create_request(tx.id, tenant.id, db)
    assert req.status == "pending"
    assert req.transaction_id == tx.id


def test_process_decision(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id, role="approver")
    approver = Approver(id=None, tenant_id=tenant.id, user_id=user.id, min_amount=0, max_amount=None, next_approver_id=None, priority=1)
    db.add(approver)
    db.commit()
    db.refresh(approver)

    asset = create_account(AccountCreate(code="1111", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="2222", name="Revenue", account_type="income"), tenant.id, db)
    tx = create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("100.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("100.00")),
            ],
        ),
        tenant.id, user.id, db,
    )
    req = create_request(tx.id, tenant.id, db)
    resolved = process_decision(req.id, approver.id, "approved", db, notes="Looks good")
    assert resolved.status == "approved"
    assert resolved.resolved_at is not None


def test_get_pending(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="3333", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="4444", name="Revenue", account_type="income"), tenant.id, db)
    tx = create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("200.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("200.00")),
            ],
        ),
        tenant.id, user.id, db,
    )
    create_request(tx.id, tenant.id, db)
    pending = get_pending(tenant.id, db)
    assert len(pending) == 1
