from datetime import date

from sqlalchemy.orm import Session

from src.accounts.models import Account
from src.ledger.models import LedgerEntry
from src.reports.aggregator import aggregate_periods, to_display_amount
from src.reports.schemas import IncomeStatement, BalanceSheet, CashFlowStatement


def generate_income_statement(tenant_id, start_date, end_date, db):
    periods = aggregate_periods(tenant_id, start_date, end_date, db)
    total_revenue = 0
    total_expenses = 0

    for period in periods:
        entries = (
            db.query(LedgerEntry)
            .join(Account)
            .filter(
                LedgerEntry.period_id == period.id,
                Account.tenant_id == tenant_id,
            )
            .all()
        )
        for entry in entries:
            account = db.query(Account).filter(Account.id == entry.account_id).first()
            if account is None:
                continue
            if account.account_type == "income":
                total_revenue += entry.amount
            elif account.account_type == "expense":
                total_expenses += entry.amount

    net = total_revenue - total_expenses
    return IncomeStatement(
        tenant_id=str(tenant_id),
        start_date=start_date,
        end_date=end_date,
        total_revenue=to_display_amount(total_revenue),
        total_expenses=to_display_amount(total_expenses),
        net_income=to_display_amount(net),
    )


def generate_balance_sheet(tenant_id, as_of_date, db):
    periods = aggregate_periods(tenant_id, date(2000, 1, 1), as_of_date, db)
    total_assets = 0
    total_liabilities = 0
    total_equity = 0

    for period in periods:
        entries = (
            db.query(LedgerEntry)
            .join(Account)
            .filter(
                LedgerEntry.period_id == period.id,
                Account.tenant_id == tenant_id,
            )
            .all()
        )
        for entry in entries:
            account = db.query(Account).filter(Account.id == entry.account_id).first()
            if account is None:
                continue
            if account.account_type == "asset":
                total_assets += entry.amount
            elif account.account_type == "liability":
                total_liabilities += entry.amount
            elif account.account_type == "equity":
                total_equity += entry.amount

    return BalanceSheet(
        tenant_id=str(tenant_id),
        as_of_date=as_of_date,
        total_assets=to_display_amount(total_assets),
        total_liabilities=to_display_amount(total_liabilities),
        total_equity=to_display_amount(total_equity),
    )
