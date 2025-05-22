import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException

from src.accounts.service import create_account, get_account, close_account, get_balance, get_running_balance
from src.accounts.schemas import AccountCreate
from src.budgets.service import create_budget, check_headroom, compute_utilization, get_budget
from src.budgets.schemas import BudgetCreate
from src.transactions.service import create_transaction, void_transaction, get_transaction, list_transactions, dispute_transaction, resolve_dispute
from src.transactions.schemas import TransactionCreate, TransactionLineCreate
from src.errors.base import NotFoundError, ConflictError
from src.ledger.engine import get_or_create_period, close_period, post_entry, verify_balance, reopen_period
from src.ledger.models import LedgerEntry, LedgerPeriod
from src.tenants.service import create_tenant, suspend_tenant, reactivate_tenant
from src.tenants.schemas import TenantCreate
from src.audit.service import log_event, query_logs


class TestCrossModuleFlow:
    def test_account_budget_transaction_void_flow(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)

        asset = create_account(
            AccountCreate(code="IM1000", name="Checking", account_type="asset"),
            tenant.id, db,
        )
        income = create_account(
            AccountCreate(code="IM4000", name="Revenue", account_type="income"),
            tenant.id, db,
        )

        budget = create_budget(
            BudgetCreate(
                account_id=asset.id,
                name="Annual Budget",
                period_start="2020-01-01",
                period_end="2030-12-31",
                amount=Decimal("5000.00"),
            ),
            tenant.id, db,
        )
        assert budget.amount == 500000

        headroom_before = check_headroom(asset.id, 50000, date(2025, 6, 1), tenant.id, db)
        assert headroom_before is True

        tx = create_transaction(
            TransactionCreate(
                reference="INT-001",
                description="Test cross-module flow",
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("1000.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("1000.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        assert tx.status == "posted"

        util = compute_utilization(budget.id, db)
        assert util.utilized == 100000
        assert util.utilization_pct > 0

        headroom_after = check_headroom(asset.id, 200000, date(2025, 6, 1), tenant.id, db)
        assert headroom_after is True

        headroom_exceed = check_headroom(asset.id, 500000, date(2025, 6, 1), tenant.id, db)
        assert headroom_exceed is False

        void_transaction(tx.id, tenant.id, db, reason="Correction needed")

        util_after_void = compute_utilization(budget.id, db)
        assert util_after_void.utilized == 0

        budget_obj = get_budget(budget.id, tenant.id, db)
        assert budget_obj.id == budget.id

    def test_create_void_and_recreate(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="IM2000", name="Bank", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="IM5000", name="Sales", account_type="income"), tenant.id, db)

        tx1 = create_transaction(
            TransactionCreate(
                reference="REPL-001",
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("200.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("200.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        void_transaction(tx1.id, tenant.id, db, reason="Replace")

        tx2 = create_transaction(
            TransactionCreate(
                reference="REPL-002",
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("250.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("250.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        assert tx2.reference == "REPL-002"
        result = list_transactions(tenant.id, db)
        assert len(result["items"]) == 2

        from src.transactions.models import TransactionLine
        from sqlalchemy import func
        total_debits = db.query(func.sum(TransactionLine.amount)).filter(
            TransactionLine.account_id == asset.id,
        ).scalar() or 0
        assert total_debits == 45000

    def test_period_lifecycle_with_entries(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="IM3000", name="Cash", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="IM6000", name="Revenue", account_type="income"), tenant.id, db)

        period = get_or_create_period(tenant.id, "PeriodLifecycle", db)
        assert period.is_closed is False

        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("500.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("500.00")),
                ],
            ),
            tenant.id, user.id, db,
        )

        debit_entry = post_entry(tx.id, asset.id, 50000, "debit", period.id, tenant.id, db)
        assert debit_entry.amount == 50000
        assert debit_entry.entry_type == "debit"

        credit_entry = post_entry(tx.id, income.id, 50000, "credit", period.id, tenant.id, db)
        assert credit_entry.amount == 50000
        assert credit_entry.entry_type == "credit"

        assert verify_balance(period.id, db) is True

        closed = close_period(period.id, tenant.id, db)
        assert closed.is_closed is True
        assert closed.closed_at is not None

        with pytest.raises(ConflictError):
            close_period(period.id, tenant.id, db)


class TestErrorPropagation:
    def test_nonexistent_account_in_transaction(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        fake_id = uuid.uuid4()
        real_account = create_account(
            AccountCreate(code="IM7000", name="Real", account_type="asset"),
            tenant.id, db,
        )
        with pytest.raises(NotFoundError):
            create_transaction(
                TransactionCreate(
                    lines=[
                        TransactionLineCreate(account_id=fake_id, entry_type="debit", amount=Decimal("100.00")),
                        TransactionLineCreate(account_id=real_account.id, entry_type="credit", amount=Decimal("100.00")),
                    ],
                ),
                tenant.id, user.id, db,
            )

    def test_closed_account_rejects_transaction(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="IM8000", name="ClosedAcc", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="IM9000", name="Income", account_type="income"), tenant.id, db)
        close_account(asset.id, tenant.id, db)

        with pytest.raises(ConflictError):
            create_transaction(
                TransactionCreate(
                    lines=[
                        TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("100.00")),
                        TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("100.00")),
                    ],
                ),
                tenant.id, user.id, db,
            )

    def test_overlapping_budget_raises_conflict(self, db, make_tenant):
        tenant = make_tenant()
        account = create_account(
            AccountCreate(code="IM2222", name="BudgetAcc", account_type="asset"),
            tenant.id, db,
        )
        create_budget(
            BudgetCreate(
                account_id=account.id,
                name="First",
                period_start="2025-01-01",
                period_end="2025-12-31",
                amount=Decimal("1000.00"),
            ),
            tenant.id, db,
        )
        with pytest.raises(ConflictError):
            create_budget(
                BudgetCreate(
                    account_id=account.id,
                    name="Second",
                    period_start="2025-06-01",
                    period_end="2026-06-01",
                    amount=Decimal("2000.00"),
                ),
                tenant.id, db,
            )


class TestTenantIsolation:
    def test_cross_tenant_account_isolation(self, db, make_tenant):
        t1 = make_tenant(slug="iso-t1")
        t2 = make_tenant(slug="iso-t2")

        a1 = create_account(AccountCreate(code="ISO001", name="T1 Account", account_type="asset"), t1.id, db)
        create_account(AccountCreate(code="ISO001", name="T2 Account", account_type="asset"), t2.id, db)

        from src.accounts.service import list_accounts
        t1_accounts = list_accounts(t1.id, db)
        t2_accounts = list_accounts(t2.id, db)

        assert len(t1_accounts) == 1
        assert len(t2_accounts) == 1
        assert t1_accounts[0].id == a1.id
        assert t1_accounts[0].tenant_id == t1.id
        assert t2_accounts[0].tenant_id == t2.id

    def test_cross_tenant_transaction_isolation(self, db, make_tenant, make_user):
        t1 = make_tenant(slug="iso-tx1")
        t2 = make_tenant(slug="iso-tx2")
        u1 = make_user(tenant_id=t1.id)
        u2 = make_user(tenant_id=t2.id)

        a1 = create_account(AccountCreate(code="TX001", name="T1 Asset", account_type="asset"), t1.id, db)
        i1 = create_account(AccountCreate(code="TX002", name="T1 Income", account_type="income"), t1.id, db)
        a2 = create_account(AccountCreate(code="TX001", name="T2 Asset", account_type="asset"), t2.id, db)
        i2 = create_account(AccountCreate(code="TX002", name="T2 Income", account_type="income"), t2.id, db)

        create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=a1.id, entry_type="debit", amount=Decimal("100.00")),
                    TransactionLineCreate(account_id=i1.id, entry_type="credit", amount=Decimal("100.00")),
                ],
            ),
            t1.id, u1.id, db,
        )
        create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=a2.id, entry_type="debit", amount=Decimal("200.00")),
                    TransactionLineCreate(account_id=i2.id, entry_type="credit", amount=Decimal("200.00")),
                ],
            ),
            t2.id, u2.id, db,
        )

        t1_txs = list_transactions(t1.id, db)
        t2_txs = list_transactions(t2.id, db)
        assert len(t1_txs["items"]) == 1
        assert len(t2_txs["items"]) == 1
        assert t1_txs["items"][0].tenant_id == t1.id
        assert t2_txs["items"][0].tenant_id == t2.id

    def test_cross_tenant_budget_isolation(self, db, make_tenant):
        t1 = make_tenant(slug="iso-b1")
        t2 = make_tenant(slug="iso-b2")
        a1 = create_account(AccountCreate(code="BUD001", name="T1 Account", account_type="asset"), t1.id, db)
        a2 = create_account(AccountCreate(code="BUD001", name="T2 Account", account_type="asset"), t2.id, db)

        b1 = create_budget(
            BudgetCreate(account_id=a1.id, name="T1 Bud", period_start="2025-01-01", period_end="2025-12-31", amount=Decimal("1000.00")),
            t1.id, db,
        )
        create_budget(
            BudgetCreate(account_id=a2.id, name="T2 Bud", period_start="2025-01-01", period_end="2025-12-31", amount=Decimal("2000.00")),
            t2.id, db,
        )

        from src.budgets.service import list_budgets
        t1_budgets = list_budgets(t1.id, db)
        t2_budgets = list_budgets(t2.id, db)
        assert len(t1_budgets) == 1
        assert len(t2_budgets) == 1
        assert t1_budgets[0].tenant_id == t1.id
        assert t2_budgets[0].tenant_id == t2.id

    def test_cross_tenant_account_not_found(self, db, make_tenant):
        t1 = make_tenant()
        t2 = make_tenant()
        a1 = create_account(AccountCreate(code="ISO100", name="T1 Only", account_type="asset"), t1.id, db)
        with pytest.raises(NotFoundError):
            get_account(a1.id, t2.id, db)


class TestIdempotency:
    def test_void_twice_raises_conflict(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="ID001", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="ID002", name="Income", account_type="income"), tenant.id, db)
        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("100.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("100.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        void_transaction(tx.id, tenant.id, db, reason="First void")
        with pytest.raises(ConflictError):
            void_transaction(tx.id, tenant.id, db, reason="Second void")

    def test_close_account_twice_raises_conflict(self, db, make_tenant):
        tenant = make_tenant()
        account = create_account(
            AccountCreate(code="ID003", name="CloseTwice", account_type="asset"),
            tenant.id, db,
        )
        close_account(account.id, tenant.id, db)
        with pytest.raises(ConflictError):
            close_account(account.id, tenant.id, db)

    def test_close_period_twice_raises_conflict(self, db, make_tenant):
        tenant = make_tenant()
        period = get_or_create_period(tenant.id, "IdempotentPeriod", db)
        close_period(period.id, tenant.id, db)
        with pytest.raises(ConflictError):
            close_period(period.id, tenant.id, db)

    def test_reopen_and_reclose_period(self, db, make_tenant):
        tenant = make_tenant()
        period = get_or_create_period(tenant.id, "ReopenPeriod", db)
        close_period(period.id, tenant.id, db)
        reopened = reopen_period(period.id, tenant.id, db)
        assert reopened.is_closed is False
        assert reopened.closed_at is None
        closed_again = close_period(period.id, tenant.id, db)
        assert closed_again.is_closed is True


class TestDisputeFlow:
    def test_dispute_and_resolve(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="DIS001", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="DIS002", name="Income", account_type="income"), tenant.id, db)

        tx = create_transaction(
            TransactionCreate(
                reference="DISPUTE-TEST",
                description="To be disputed",
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("500.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("500.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        assert tx.status == "posted"

        disputed = dispute_transaction(tx.id, tenant.id, "Customer claims billing error", db)
        assert disputed.status == "disputed"

        resolved = resolve_dispute(tx.id, tenant.id, db)
        assert resolved.status == "posted"

        voided = void_transaction(tx.id, tenant.id, db, reason="Resolved and voided")
        assert voided.status == "voided"
