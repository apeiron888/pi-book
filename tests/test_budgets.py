from datetime import datetime, timezone
from decimal import Decimal

from src.accounts.schemas import AccountCreate
from src.accounts.service import create_account
from src.budgets.schemas import BudgetCreate
from src.budgets.service import create_budget, check_headroom, compute_utilization
from src.transactions.schemas import TransactionCreate, TransactionLineCreate
from src.transactions.service import create_transaction, void_transaction


def _period_wide_enough():
    return ("2020-01-01", "2030-12-31")


def test_create_budget(db, make_tenant):
    tenant = make_tenant()
    asset = create_account(AccountCreate(code="1000", name="Cash", account_type="asset"), tenant.id, db)

    budget = create_budget(
        BudgetCreate(
            account_id=asset.id,
            name="Test Budget",
            period_start="2020-01-01",
            period_end="2030-12-31",
            amount=Decimal("10000.00"),
        ),
        tenant.id,
        db,
    )
    assert budget.name == "Test Budget"
    assert budget.amount == 1000000


def test_check_headroom_within_budget(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="2000", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="3000", name="Revenue", account_type="income"), tenant.id, db)
    ps, pe = _period_wide_enough()

    create_budget(
        BudgetCreate(account_id=asset.id, name="Budget", period_start=ps, period_end=pe, amount=Decimal("1000.00")),
        tenant.id, db,
    )

    create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("300.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("300.00")),
            ],
        ),
        tenant.id, user.id, db,
    )

    assert check_headroom(asset.id, 50000, datetime.now(timezone.utc).date(), tenant.id, db) is True


def test_check_headroom_exceeds_budget(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="4000", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="5000", name="Revenue", account_type="income"), tenant.id, db)
    ps, pe = _period_wide_enough()

    create_budget(
        BudgetCreate(account_id=asset.id, name="Budget", period_start=ps, period_end=pe, amount=Decimal("500.00")),
        tenant.id, db,
    )

    create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("400.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("400.00")),
            ],
        ),
        tenant.id, user.id, db,
    )

    assert check_headroom(asset.id, 20000, datetime.now(timezone.utc).date(), tenant.id, db) is False


def test_utilization_after_void(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="6000", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="7000", name="Revenue", account_type="income"), tenant.id, db)
    ps, pe = _period_wide_enough()

    budget = create_budget(
        BudgetCreate(account_id=asset.id, name="Budget", period_start=ps, period_end=pe, amount=Decimal("1000.00")),
        tenant.id, db,
    )

    tx = create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("500.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("500.00")),
            ],
        ),
        tenant.id, user.id, db,
    )

    util_before = compute_utilization(budget.id, db)
    assert util_before.utilized > 0

    void_transaction(tx.id, tenant.id, db, reason="Test void")

    # INTENTIONAL BUG (Task 05): filters by voided_at IS NULL instead of status != "voided"
    # This check is inconsistent; a transaction could be voided by status without voided_at set
    util_after = compute_utilization(budget.id, db)
    assert util_after.utilized == 0  # voided transaction excluded from utilization
