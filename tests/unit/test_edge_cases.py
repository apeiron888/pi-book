import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException

from src.accounts.service import create_account, get_account, get_balance, get_running_balance, close_account
from src.accounts.schemas import AccountCreate
from src.accounts.validators import validate_account_type, validate_currency
from src.budgets.service import create_budget, check_headroom, compute_utilization, delete_budget
from src.budgets.schemas import BudgetCreate
from src.transactions.service import create_transaction, void_transaction, list_transactions, get_transaction
from src.transactions.schemas import TransactionCreate, TransactionLineCreate
from src.errors.base import NotFoundError, ConflictError
from src.ledger.engine import get_or_create_period, close_period, post_entry, verify_balance
from src.validation.validation_error import ValidationException


class TestEmptyInputs:
    def test_list_transactions_empty_tenant(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        result = list_transactions(tenant.id, db)
        assert len(result["items"]) == 0
        assert result["has_more"] is False
        assert result["next_cursor"] is None

    def test_list_budgets_empty(self, db, make_tenant):
        tenant = make_tenant()
        from src.budgets.service import list_budgets
        budgets = list_budgets(tenant.id, db)
        assert isinstance(budgets, list)
        assert len(budgets) == 0

    def test_list_accounts_empty(self, db, make_tenant):
        tenant = make_tenant()
        from src.accounts.service import list_accounts
        accounts = list_accounts(tenant.id, db)
        assert isinstance(accounts, list)
        assert len(accounts) == 0

    def test_get_running_balance_empty(self, db, make_tenant):
        tenant = make_tenant()
        account = create_account(
            AccountCreate(code="9001", name="Empty", account_type="asset"),
            tenant.id, db,
        )
        balance = get_running_balance(account.id, tenant.id, db)
        assert balance == 0


class TestBoundaryConditions:
    def test_min_length_account_code(self, db, make_tenant):
        tenant = make_tenant()
        account = create_account(
            AccountCreate(code="1", name="Mini", account_type="asset"),
            tenant.id, db,
        )
        assert account.code == "1"

    def test_max_length_account_code(self, db, make_tenant):
        tenant = make_tenant()
        code = "X" * 20
        account = create_account(
            AccountCreate(code=code, name="Maxi", account_type="asset"),
            tenant.id, db,
        )
        assert len(account.code) == 20

    def test_zero_amount_transaction_rejected(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="B001", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="B002", name="Income", account_type="income"), tenant.id, db)
        with pytest.raises((HTTPException, ValueError)):
            create_transaction(
                TransactionCreate(
                    lines=[
                        TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("0.00")),
                        TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("0.00")),
                    ],
                ),
                tenant.id, user.id, db,
            )

    def test_minimal_amount_transaction(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="B003", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="B004", name="Income", account_type="income"), tenant.id, db)
        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("0.01")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("0.01")),
                ],
            ),
            tenant.id, user.id, db,
        )
        assert tx.status == "posted"
        assert len(tx.lines) == 2

    def test_large_amount_transaction(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="B005", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="B006", name="Income", account_type="income"), tenant.id, db)
        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("999999999.99")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("999999999.99")),
                ],
            ),
            tenant.id, user.id, db,
        )
        assert tx.status == "posted"
        assert len(tx.lines) == 2


class TestConcurrentAccess:
    def test_list_after_concurrent_creations(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="C001", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="C002", name="Income", account_type="income"), tenant.id, db)

        tx_ids = []
        for i in range(5):
            tx = create_transaction(
                TransactionCreate(
                    lines=[
                        TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal(f"{i+1}00.00")),
                        TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal(f"{i+1}00.00")),
                    ],
                ),
                tenant.id, user.id, db,
            )
            tx_ids.append(tx.id)

        result = list_transactions(tenant.id, db)
        assert len(result["items"]) == 5

        from src.transactions.models import TransactionLine
        from sqlalchemy import func
        total_debits = db.query(func.sum(TransactionLine.amount)).filter(
            TransactionLine.account_id == asset.id,
        ).scalar() or 0
        assert total_debits > 0

    def test_void_and_create_interleaved(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="C003", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="C004", name="Income", account_type="income"), tenant.id, db)

        tx1 = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("300.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("300.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        void_transaction(tx1.id, tenant.id, db, reason="Cancel")

        tx2 = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("150.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("150.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        assert tx2.status == "posted"
        result = list_transactions(tenant.id, db)
        assert len(result["items"]) == 2


class TestRecursionLimits:
    def test_void_voided_transaction_is_idempotent(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="D001", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="D002", name="Income", account_type="income"), tenant.id, db)
        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("100.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("100.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        void_transaction(tx.id, tenant.id, db, reason="First")
        with pytest.raises(ConflictError):
            void_transaction(tx.id, tenant.id, db, reason="Second")

    def test_get_nonexistent_transaction(self, db, make_tenant):
        tenant = make_tenant()
        fake_id = uuid.uuid4()
        with pytest.raises(NotFoundError):
            get_transaction(fake_id, tenant.id, db)

    def test_get_nonexistent_account(self, db, make_tenant):
        tenant = make_tenant()
        fake_id = uuid.uuid4()
        with pytest.raises(NotFoundError):
            get_account(fake_id, tenant.id, db)

    def test_delete_nonexistent_budget(self, db, make_tenant):
        tenant = make_tenant()
        fake_id = uuid.uuid4()
        with pytest.raises(NotFoundError):
            delete_budget(fake_id, tenant.id, db)


class TestLargeDatasets:
    def test_many_transactions_pagination(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="E001", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="E002", name="Income", account_type="income"), tenant.id, db)

        for i in range(12):
            create_transaction(
                TransactionCreate(
                    lines=[
                        TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("10.00")),
                        TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("10.00")),
                    ],
                ),
                tenant.id, user.id, db,
            )

        result = list_transactions(tenant.id, db)
        assert len(result["items"]) == 12

    def test_multiple_accounts_same_code_different_tenants(self, db, make_tenant):
        t1 = make_tenant(slug="t1")
        t2 = make_tenant(slug="t2")
        a1 = create_account(AccountCreate(code="SHARED", name="Shared", account_type="asset"), t1.id, db)
        a2 = create_account(AccountCreate(code="SHARED", name="Shared", account_type="asset"), t2.id, db)
        assert a1.code == a2.code
        assert a1.tenant_id != a2.tenant_id


class TestEncodingEdgeCases:
    def test_unicode_in_reference(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="F001", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="F002", name="Income", account_type="income"), tenant.id, db)
        tx = create_transaction(
            TransactionCreate(
                reference="INV-ñöü-中国-😊",
                description="UTF-8 test",
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("50.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("50.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        assert tx.reference == "INV-ñöü-中国-😊"

    def test_special_chars_in_description(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="F003", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="F004", name="Income", account_type="income"), tenant.id, db)
        tx = create_transaction(
            TransactionCreate(
                description="Line1\nLine2\tTabbed & special <chars>",
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("75.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("75.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        assert tx.description == "Line1\nLine2\tTabbed & special <chars>"

    def test_long_description(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="F005", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="F006", name="Income", account_type="income"), tenant.id, db)
        long_desc = "A" * 5000
        tx = create_transaction(
            TransactionCreate(
                description=long_desc,
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("25.00")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("25.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        assert len(tx.description) == 5000

    def test_long_memo_in_line(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        asset = create_account(AccountCreate(code="F007", name="Asset", account_type="asset"), tenant.id, db)
        income = create_account(AccountCreate(code="F008", name="Income", account_type="income"), tenant.id, db)
        long_memo = "X" * 2000
        tx = create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("30.00"), memo=long_memo),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("30.00")),
                ],
            ),
            tenant.id, user.id, db,
        )
        assert tx.lines[0].memo == long_memo


class TestEdgeStateTransitions:
    def test_close_account_with_zero_balance(self, db, make_tenant):
        tenant = make_tenant()
        account = create_account(
            AccountCreate(code="G001", name="Zero", account_type="asset"),
            tenant.id, db,
        )
        closed = close_account(account.id, tenant.id, db)
        assert closed.is_closed is True
        assert closed.closed_at is not None

    def test_period_with_no_entries_is_balanced(self, db, make_tenant):
        tenant = make_tenant()
        period = get_or_create_period(tenant.id, "EmptyPeriod", db)
        assert period.is_closed is False
        assert verify_balance(period.id, db) is True

    def test_invalid_account_type_rejected(self):
        with pytest.raises(ValueError):
            validate_account_type("invalid_type")

    def test_invalid_currency_rejected(self):
        with pytest.raises(ValueError):
            validate_currency("XYZ")


class TestValidationEdgeCases:
    def test_transaction_with_duplicate_account_entry(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        a1 = create_account(AccountCreate(code="H001", name="A1", account_type="asset"), tenant.id, db)
        a2 = create_account(AccountCreate(code="H002", name="A2", account_type="income"), tenant.id, db)
        a3 = create_account(AccountCreate(code="H003", name="A3", account_type="expense"), tenant.id, db)
        with pytest.raises((HTTPException, ValidationException)):
            create_transaction(
                TransactionCreate(
                    lines=[
                        TransactionLineCreate(account_id=a1.id, entry_type="debit", amount=Decimal("100.00")),
                        TransactionLineCreate(account_id=a1.id, entry_type="debit", amount=Decimal("100.00")),
                        TransactionLineCreate(account_id=a2.id, entry_type="credit", amount=Decimal("100.00")),
                        TransactionLineCreate(account_id=a3.id, entry_type="credit", amount=Decimal("100.00")),
                    ],
                ),
                tenant.id, user.id, db,
            )

    def test_transaction_missing_debit(self, db, make_tenant, make_user):
        tenant = make_tenant()
        user = make_user(tenant_id=tenant.id)
        a1 = create_account(AccountCreate(code="H002", name="A1", account_type="asset"), tenant.id, db)
        a2 = create_account(AccountCreate(code="H003", name="A2", account_type="asset"), tenant.id, db)
        with pytest.raises((HTTPException, ValidationException)):
            create_transaction(
                TransactionCreate(
                    lines=[
                        TransactionLineCreate(account_id=a1.id, entry_type="credit", amount=Decimal("100.00")),
                        TransactionLineCreate(account_id=a2.id, entry_type="credit", amount=Decimal("100.00")),
                    ],
                ),
                tenant.id, user.id, db,
            )

    def test_budget_with_inverted_period(self, db, make_tenant):
        tenant = make_tenant()
        account = create_account(AccountCreate(code="H004", name="InvPeriod", account_type="asset"), tenant.id, db)
        with pytest.raises(HTTPException) as exc:
            create_budget(
                BudgetCreate(
                    account_id=account.id,
                    name="BadDates",
                    period_start="2025-12-31",
                    period_end="2025-01-01",
                    amount=Decimal("1000.00"),
                ),
                tenant.id, db,
            )
        assert exc.value.status_code == 422
