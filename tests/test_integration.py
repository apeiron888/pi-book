from datetime import date
from decimal import Decimal

from src.accounts.schemas import AccountCreate
from src.accounts.service import create_account
from src.approvals.models import Approver
from src.approvals.service import create_request, process_decision
from src.budgets.schemas import BudgetCreate
from src.budgets.service import create_budget, compute_utilization
from src.ledger.engine import get_or_create_period, close_period, verify_balance
from src.reports.service import generate_income_statement
from src.transactions.schemas import TransactionCreate, TransactionLineCreate
from src.transactions.service import create_transaction, void_transaction


def test_full_flow(db, make_tenant, make_user):
    tenant = make_tenant(slug="full-flow")
    user = make_user(tenant_id=tenant.id, role="accountant")

    asset = create_account(AccountCreate(code="1000", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="4000", name="Revenue", account_type="income"), tenant.id, db)
    expense = create_account(AccountCreate(code="5000", name="Rent", account_type="expense"), tenant.id, db)

    budget = create_budget(
        BudgetCreate(
            account_id=asset.id,
            name="Annual",
            period_start="2020-01-01",
            period_end="2030-12-31",
            amount=Decimal("10000.00"),
        ),
        tenant.id, db,
    )

    tx = create_transaction(
        TransactionCreate(
            reference="INV-001",
            description="First sale",
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("500.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("500.00")),
            ],
        ),
        tenant.id, user.id, db,
    )
    assert tx.status == "posted"

    util = compute_utilization(budget.id, db)
    assert util.utilized > 0

    void_transaction(tx.id, tenant.id, db)

    approver = Approver(id=None, tenant_id=tenant.id, user_id=user.id, min_amount=0, max_amount=None, next_approver_id=None, priority=1)
    db.add(approver)
    db.commit()
    db.refresh(approver)

    tx2 = create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("200.00")),
                TransactionLineCreate(account_id=expense.id, entry_type="credit", amount=Decimal("200.00")),
            ],
        ),
        tenant.id, user.id, db,
    )

    req = create_request(tx2.id, tenant.id, db)
    assert req.status == "pending"

    resolved = process_decision(req.id, approver.id, "approved", db)
    assert resolved.status == "approved"

    period = get_or_create_period(tenant.id, "Integration", db)
    period.start_date = date(2020, 1, 1)
    period.end_date = date(2030, 12, 31)
    db.commit()

    assert verify_balance(period.id, db) is True

    stmt = generate_income_statement(tenant.id, date(2020, 1, 1), date(2030, 12, 31), db)
    assert stmt.total_revenue is not None
