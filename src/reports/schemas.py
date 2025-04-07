from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class IncomeStatement(BaseModel):
    tenant_id: str
    start_date: date
    end_date: date
    total_revenue: str
    total_expenses: str
    net_income: str


class BalanceSheet(BaseModel):
    tenant_id: str
    as_of_date: date
    total_assets: str
    total_liabilities: str
    total_equity: str


class CashFlowStatement(BaseModel):
    tenant_id: str
    start_date: date
    end_date: date
    operating_cash_flow: str
    investing_cash_flow: str
    financing_cash_flow: str
