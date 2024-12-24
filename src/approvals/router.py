import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.approvals.schemas import ApprovalRequestCreate, DecisionCreate, ApprovalStatus
from src.approvals.service import create_request, process_decision, get_pending
from src.auth.models import User
from src.dependencies import get_db, get_current_user

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.post("/request", response_model=ApprovalStatus, status_code=201)
def request_approval(
    data: ApprovalRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return create_request(data.transaction_id, current_user.tenant_id, db)


@router.post("/{request_id}/approve", response_model=ApprovalStatus)
def approve(
    request_id: uuid.UUID,
    data: DecisionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return process_decision(request_id, data.approver_id, "approved", db, data.notes)


@router.post("/{request_id}/reject", response_model=ApprovalStatus)
def reject(
    request_id: uuid.UUID,
    data: DecisionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return process_decision(request_id, data.approver_id, "rejected", db, data.notes)


@router.get("/pending", response_model=list[ApprovalStatus])
def pending(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_pending(current_user.tenant_id, db)
