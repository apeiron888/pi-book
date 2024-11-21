import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.models import User
from src.dependencies import get_db, get_current_user
from src.ledger.engine import close_period, verify_balance
from src.ledger.schemas import TrialBalance

router = APIRouter(prefix="/ledger", tags=["ledger"])


@router.post("/periods/{period_id}/close")
def close(
    period_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return close_period(period_id, current_user.tenant_id, db)


@router.get("/trial-balance", response_model=TrialBalance)
def trial_balance(
    period_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    balanced = verify_balance(period_id, db)
    return TrialBalance(total_debits=0, total_credits=0, balanced=balanced)
