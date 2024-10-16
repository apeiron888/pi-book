import uuid
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.accounts.schemas import AccountCreate, AccountResponse, BalanceSummary
from src.accounts.service import create_account, get_account, get_balance, close_account
from src.dependencies import get_db, get_current_user
from src.auth.models import User

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.post("", response_model=AccountResponse, status_code=201)
def create(data: AccountCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return create_account(data, current_user.tenant_id, db)


@router.get("/{account_id}", response_model=AccountResponse)
def read(account_id: uuid.UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return get_account(account_id, current_user.tenant_id, db)


@router.get("/{account_id}/balance", response_model=BalanceSummary)
def read_balance(
    account_id: uuid.UUID,
    period_start: date,
    period_end: date,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    balance = get_balance(account_id, period_start, period_end, current_user.tenant_id, db)
    return BalanceSummary(account_id=account_id, balance=balance, currency="USD")


@router.post("/{account_id}/close", response_model=AccountResponse)
def close(account_id: uuid.UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return close_account(account_id, current_user.tenant_id, db)
