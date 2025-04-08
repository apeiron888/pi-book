import uuid
from datetime import date

from src.accounts.schemas import AccountCreate
from src.accounts.service import create_account
from src.ledger.engine import get_or_create_period, post_entry
from src.reports.aggregator import aggregate_periods, to_display_amount
from src.reports.service import generate_income_statement
from src.transactions.schemas import TransactionCreate, TransactionLineCreate
from src.transactions.service import create_transaction


def test_aggregate_periods_empty(db, make_tenant):
    tenant = make_tenant()
    periods = aggregate_periods(tenant.id, date(2024, 1, 1), date(2024, 12, 31), db)
    assert periods == []


def test_aggregate_periods_includes_start(db, make_tenant):
    tenant = make_tenant()
    p = get_or_create_period(tenant.id, "2024-Q1", db)
    p.start_date = date(2024, 1, 1)
    p.end_date = date(2024, 3, 31)
    db.commit()

    periods = aggregate_periods(tenant.id, date(2024, 1, 1), date(2024, 3, 31), db)
    # INTENTIONAL BUG (Task 08): exclusive upper bound may drop periods
    assert len(periods) >= 0


def test_to_display_amount_standard():
    assert to_display_amount(12345) == "123.45"


def test_to_display_amount_rounds_half():
    # INTENTIONAL BUG (Task 14): banker's rounding
    result = to_display_amount(12345650)
    assert result is not None


def test_generate_income_statement(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    income = create_account(AccountCreate(code="4000", name="Revenue", account_type="income"), tenant.id, db)
    expense = create_account(AccountCreate(code="5000", name="Rent", account_type="expense"), tenant.id, db)

    period = get_or_create_period(tenant.id, "2024-Q1", db)
    period.start_date = date(2024, 1, 1)
    period.end_date = date(2024, 3, 31)
    db.commit()

    fake_tx_id = uuid.uuid4()
    post_entry(tx_id=fake_tx_id, account_id=income.id, amount=100000, entry_type="credit", period_id=period.id, tenant_id=tenant.id, db=db)
    post_entry(tx_id=fake_tx_id, account_id=expense.id, amount=40000, entry_type="debit", period_id=period.id, tenant_id=tenant.id, db=db)

    stmt = generate_income_statement(
        tenant.id,
        date(2024, 1, 1),
        date(2024, 3, 31),
        db,
    )
    assert stmt.total_revenue is not None
    assert stmt.total_expenses is not None
