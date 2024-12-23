import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.approvals.models import ApprovalRequest, ApprovalDecision
from src.approvals.resolver import resolve_approval_chain
from src.transactions.models import Transaction


def create_request(transaction_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> ApprovalRequest:
    tx = db.query(Transaction).filter(Transaction.id == transaction_id, Transaction.tenant_id == tenant_id).first()
    if tx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")

    request = ApprovalRequest(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        transaction_id=transaction_id,
        status="pending",
        created_at=datetime.now(timezone.utc),
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


def process_decision(
    request_id: uuid.UUID,
    approver_id: uuid.UUID,
    decision: str,
    db: Session,
    notes: str | None = None,
) -> ApprovalRequest:
    req = db.query(ApprovalRequest).filter(ApprovalRequest.id == request_id).first()
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if req.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Approval request already resolved")

    decision_record = ApprovalDecision(
        id=uuid.uuid4(),
        request_id=request_id,
        approver_id=approver_id,
        decision=decision,
        decided_at=datetime.now(timezone.utc),
        notes=notes,
    )
    db.add(decision_record)

    req.status = decision
    req.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(req)
    return req


def get_pending(tenant_id: uuid.UUID, db: Session) -> list[ApprovalRequest]:
    return (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.tenant_id == tenant_id, ApprovalRequest.status == "pending")
        .all()
    )


def get_approval_request(request_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> ApprovalRequest:
    req = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.id == request_id, ApprovalRequest.tenant_id == tenant_id)
        .first()
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    return req


def list_approval_requests(
    tenant_id: uuid.UUID,
    db: Session,
    status_filter: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = 1,
    per_page: int = 20,
) -> dict:
    if page < 1:
        page = 1
    if per_page < 1:
        per_page = 20
    if per_page > 100:
        per_page = 100

    query = db.query(ApprovalRequest).filter(ApprovalRequest.tenant_id == tenant_id)

    if status_filter is not None:
        valid_statuses = {"pending", "approved", "rejected", "withdrawn", "escalated"}
        if status_filter not in valid_statuses:
            raise ValueError(f"Invalid status '{status_filter}'. Must be one of {valid_statuses}")
        query = query.filter(ApprovalRequest.status == status_filter)

    if date_from is not None:
        query = query.filter(ApprovalRequest.created_at >= date_from)

    if date_to is not None:
        query = query.filter(ApprovalRequest.created_at <= date_to)

    total = query.count()

    query = query.order_by(ApprovalRequest.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)
    items = query.all()

    total_pages = max(1, (total + per_page - 1) // per_page)

    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_prev": page > 1,
    }


def withdraw_request(request_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> ApprovalRequest:
    req = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.id == request_id, ApprovalRequest.tenant_id == tenant_id)
        .first()
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if req.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot withdraw request with status '{req.status}'",
        )

    req.status = "withdrawn"
    req.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(req)
    return req


def get_decisions(request_id: uuid.UUID, db: Session) -> list[ApprovalDecision]:
    req = db.query(ApprovalRequest).filter(ApprovalRequest.id == request_id).first()
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")

    decisions = (
        db.query(ApprovalDecision)
        .filter(ApprovalDecision.request_id == request_id)
        .order_by(ApprovalDecision.decided_at.desc())
        .all()
    )
    return decisions


def escalate_stale_requests(db: Session) -> list[ApprovalRequest]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    stale_requests = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.status == "pending",
            ApprovalRequest.created_at < cutoff,
        )
        .all()
    )

    escalated = []
    for req in stale_requests:
        req.status = "escalated"
        req.resolved_at = datetime.now(timezone.utc)
        escalated.append(req)

    if escalated:
        db.commit()

    return escalated
