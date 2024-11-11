import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.models import User
from src.budgets.schemas import BudgetCreate, BudgetResponse, UtilizationReport
from src.budgets.service import create_budget, compute_utilization
from src.dependencies import get_db, get_current_user

router = APIRouter(prefix="/budgets", tags=["budgets"])


@router.post("", response_model=BudgetResponse, status_code=201)
def create(
    data: BudgetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return create_budget(data, current_user.tenant_id, db)


@router.get("/{budget_id}/utilization", response_model=UtilizationReport)
def utilization(
    budget_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return compute_utilization(budget_id, db)
