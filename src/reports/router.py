from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.auth.models import User
from src.dependencies import get_db, get_current_user
from src.reports.schemas import IncomeStatement, BalanceSheet
from src.reports.service import generate_income_statement, generate_balance_sheet

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/income-statement", response_model=IncomeStatement)
def income_statement(
    start: date = Query(...),
    end: date = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return generate_income_statement(current_user.tenant_id, start, end, db)


@router.get("/balance-sheet", response_model=BalanceSheet)
def balance_sheet(
    as_of: date = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return generate_balance_sheet(current_user.tenant_id, as_of, db)
