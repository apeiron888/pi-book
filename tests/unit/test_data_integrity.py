import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import func

from src.accounts.service import create_account, get_account, close_account, get_balance, get_running_balance
from src.accounts.schemas import AccountCreate
from src.budgets.service import create_budget, check_headroom, compute_utilization, delete_budget
from src.budgets.schemas import BudgetCreate
from src.transactions.service import create_transaction, void_transaction, get_transaction, list_transactions
from src.transactions.schemas import TransactionCreate, TransactionLineCreate
from src.transactions.models import Transaction, TransactionLine
from src.errors.base import NotFoundError, ConflictError
from src.ledger.engine import get_or_create_period, close_period, post_entry, verify_balance, reopen_period
from src.ledger.models import LedgerEntry, LedgerPeriod
from src.audit.service import log_event, query_logs
from src.audit.models import AuditLog


class TestDebitCreditBalancing:
    def test_period_debits_equal_credits(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="DB001", name="Cash", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="DB002", name="Sales", account_type="income"), tenant.id, db)
        expense = create_account(AccountCreate(code="DB003", name="Rent", account_type="expense"), tenant.id, db)

        period = get_or_create_period(tenant.id, "BalancedPeriod", db)

        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("1000.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("1000.00")),
                ],
            ),
            tenant.id, user.id, db,
        )

        for line in tx.lines:
            post_entry(tx.id, line.account_id, line.amount, line.entry_type, period.id, tenant.id, db)

        assert verify_balance(period.id, db) is True

        tx2 = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=expense.id, entry_type="debit", amount=Decimal("300.00")),
                    TransactionLineCreate(account_id=asset.id, entry_type="credit", amount=Decimal("300.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        for line in tx2.lines:
            post_entry(tx2.id, line.account_id, line.amount, line.entry_type, period.id, tenant.id, db)

        assert verify_balance(period.id, db) is True

    def test_unbalanced_period_fails_verification(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="DB004", name="Asset", account_type="asset"), tenant.id, db)
        period = get_or_create_period(tenant.id, "UnbalancedPeriod", db)

        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("500.00")),
                    TransactionLineCreate(account_id=asset.id, entry_type="credit", amount=Decimal("500.00")),
                ],
            ),
            tenant.id, user.id, db,
            # This uses same account but different entry types, so it works
        )

        for line in tx.lines:
            post_entry(tx.id, line.account_id, line.amount, line.entry_type, period.id, tenant.id, db)

        post_entry(tx.id, asset.id, 10000, "debit", period.id, tenant.id, db)

        assert verify_balance(period.id, db) is False

    def test_multiple_periods_independent_balances(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="DB005", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="DB006", name="Income", account_type="income"), tenant.id, db)

        p1 = get_or_create_period(tenant.id, "PeriodA", db)
        p2 = get_or_create_period(tenant.id, "PeriodB", db)

        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("200.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("200.00")),
                ],
            ),
            tenant.id, user.id, db,
        )

        for line in tx.lines:
            post_entry(tx.id, line.account_id, line.amount, line.entry_type, p1.id, tenant.id, db)
            post_entry(tx.id, line.account_id, line.amount, line.entry_type, p2.id, tenant.id, db)

        assert verify_balance(p1.id, db) is True
        assert verify_balance(p2.id, db) is True

        p1_debits = db.query(func.sum(LedgerEntry.amount)).filter(
            LedgerEntry.period_id == p1.id, LedgerEntry.entry_type == "debit"
        ).scalar() or 0
        p2_debits = db.query(func.sum(LedgerEntry.amount)).filter(
            LedgerEntry.period_id == p2.id, LedgerEntry.entry_type == "debit"
        ).scalar() or 0
        assert p1_debits == p2_debits


class TestClosingPeriod:
    def test_closed_period_rejects_new_entries(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="CL001", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="CL002", name="Income", account_type="income"), tenant.id, db)

        period = get_or_create_period(tenant.id, "ClosedForEntries", db)
        close_period(period.id, tenant.id, db)

        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("100.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("100.00")),
                ],
            ),
            tenant.id, user.id, db,
        )

        with pytest.raises(ConflictError):
            post_entry(tx.id, asset.id, 10000, "debit", period.id, tenant.id, db)

    def test_reopen_period_allows_entries(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="CL003", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="CL004", name="Income", account_type="income"), tenant.id, db)

        period = get_or_create_period(tenant.id, "ReopenedPeriod", db)
        close_period(period.id, tenant.id, db)
        reopen_period(period.id, tenant.id, db)

        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("300.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("300.00")),
                ],
            ),
            tenant.id, user.id, db,
        )

        debit_entry = post_entry(tx.id, asset.id, 30000, "debit", period.id, tenant.id, db)
        assert debit_entry.amount == 30000
        credit_entry = post_entry(tx.id, income.id, 30000, "credit", period.id, tenant.id, db)
        assert credit_entry.amount == 30000
        assert verify_balance(period.id, db) is True


class TestVoidingPreservesHistory:
    def test_voided_transaction_still_queryable(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="VH001", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="VH002", name="Income", account_type="income"), tenant.id, db)

        tx = create_transaction(
            TransactionCreate(
                reference="VOID-HIST",
                description="Will be voided but kept",
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("750.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("750.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        tx_id = tx.id
        void_transaction(tx.id, tenant.id, db, reason="Test preservation")

        fetched = get_transaction(tx_id, tenant.id, db)
        assert fetched.status == "voided"
        assert fetched.reference == "VOID-HIST"
        assert fetched.description == "Will be voided but kept"
        assert len(fetched.lines) == 2

    def test_voided_transaction_lines_preserved(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="VH003", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="VH004", name="Income", account_type="income"), tenant.id, db)

        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("1200.00"), memo="Main debit"),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("1200.00"), memo="Main credit"),
                ],
            ),
            tenant.id, user.id, db,
        )
        line_ids = [line.id for line in tx.lines]

        void_transaction(tx.id, tenant.id, db, reason="Preserve lines")

        lines = db.query(TransactionLine).filter(TransactionLine.transaction_id == tx.id).all()
        assert len(lines) == 2
        for line in lines:
            assert line.id in line_ids


class TestForeignKeyConstraints:
    def test_delete_budget_does_not_affect_account(self, db, make_tenant):
        tenant = make_tenant()
        account = create_account(
            AccountCreate(code="FK001", name="BudgetOwner", account_type="asset"),
            tenant.id, db,
        )
        budget = create_budget(
            BudgetCreate(
                account_id=account.id,
                name="ToDelete",
                period_start="2025-01-01",
                period_end="2025-12-31",
                amount=Decimal("500.00"),
            ),
            tenant.id, db,
        )
        delete_budget(budget.id, tenant.id, db)

        fetched = get_account(account.id, tenant.id, db)
        assert fetched.id == account.id
        assert fetched.name == "BudgetOwner"

    def test_budget_references_account_after_deletion_attempt(self, db, make_tenant):
        tenant = make_tenant()
        account = create_account(
            AccountCreate(code="FK002", name="HasBudget", account_type="asset"),
            tenant.id, db,
        )
        budget = create_budget(
            BudgetCreate(
                account_id=account.id,
                name="Linked",
                period_start="2025-01-01",
                period_end="2025-12-31",
                amount=Decimal("1000.00"),
            ),
            tenant.id, db,
        )

        assert budget.account_id == account.id

        budget_check = db.query(type(budget)).filter(type(budget).id == budget.id).first()
        assert budget_check is not None
        assert budget_check.name == "Linked"


class TestComputedValuesConsistency:
    def test_transaction_line_amounts_match_input(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="CV001", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="CV002", name="Income", account_type="income"), tenant.id, db)

        amounts = [Decimal("100.00"), Decimal("250.00"), Decimal("75.00")]
        input_cents = [int(amt * 100) for amt in amounts]
        for amt in amounts:
            create_transaction(
                TransactionCreate(
                    lines=[
                        TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=amt),
                        TransactionLineCreate(account_id=income.id, entry_type="credit", amount=amt),
                    ],
                ),
                tenant.id, user.id, db,
            )

        from sqlalchemy import func
        total_debits = db.query(func.sum(TransactionLine.amount)).filter(
            TransactionLine.account_id == asset.id,
            TransactionLine.entry_type == "debit",
        ).scalar() or 0
        assert total_debits == sum(input_cents)

        total_credits = db.query(func.sum(TransactionLine.amount)).filter(
            TransactionLine.account_id == income.id,
            TransactionLine.entry_type == "credit",
        ).scalar() or 0
        assert total_credits == sum(input_cents)

        assert total_debits == total_credits

    def test_utilization_consistent_with_transactions(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="CV003", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="CV004", name="Income", account_type="income"), tenant.id, db)

        budget = create_budget(
            BudgetCreate(
                account_id=asset.id,
                name="Consistency",
                period_start="2020-01-01",
                period_end="2030-12-31",
                amount=Decimal("2000.00"),
            ),
            tenant.id, db,
        )

        for amt in [Decimal("400.00"), Decimal("600.00"), Decimal("500.00")]:
            create_transaction(
                TransactionCreate(
                    lines=[
                        TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=amt),
                        TransactionLineCreate(account_id=income.id, entry_type="credit", amount=amt),
                    ],
                ),
                tenant.id, user.id, db,
            )

        util = compute_utilization(budget.id, db)
        expected = 40000 + 60000 + 50000
        assert util.utilized == expected
        assert util.utilized <= util.budget_amount

        budget_obj = db.query(type(budget)).filter(type(budget).id == budget.id).first()
        assert budget_obj.amount == util.budget_amount

    def test_get_balance_returns_zero_for_no_entries(self, db, make_tenant):
        tenant = make_tenant()
        account = create_account(
            AccountCreate(code="CV005", name="NoTx", account_type="asset"),
            tenant.id, db,
        )
        balance = get_balance(
            account.id,
            date(2020, 1, 1),
            date(2030, 12, 31),
            tenant.id, db,
        )
        assert balance == 0

    def test_audit_log_created_for_void(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="CV006", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="CV007", name="Income", account_type="income"), tenant.id, db)

        tx = create_transaction(
            TransactionCreate(
                reference="AUDIT-TEST",
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("100.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("100.00")),
                ],
            ),
            tenant.id, user.id, db,
        )

        void_transaction(tx.id, tenant.id, db, reason="Audit check")

        logs = query_logs({"entity_type": "transaction", "entity_id": tx.id}, tenant.id, db)
        actions = [log.action for log in logs]
        assert "void" in actions
        assert "create" in actions

    def test_closed_period_has_closed_at_timestamp(self, db, make_tenant):
        tenant = make_tenant()
        period = get_or_create_period(tenant.id, "TimestampTest", db)
        before_close = datetime.now(timezone.utc).replace(tzinfo=None)
        close_period(period.id, tenant.id, db)

        assert period.is_closed is True
        assert period.closed_at is not None
        closed_naive = period.closed_at.replace(tzinfo=None) if period.closed_at.tzinfo else period.closed_at
        assert closed_naive > before_close
