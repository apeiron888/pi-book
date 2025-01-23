import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.auth.models import User
from src.audit.service import query_logs
from src.audit.schemas import AuditLogEntry
from src.dependencies import get_db, get_current_user

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/logs", response_model=list[AuditLogEntry])
def list_logs(
    entity_type: str | None = Query(None),
    entity_id: uuid.UUID | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    filters = {}
    if entity_type:
        filters["entity_type"] = entity_type
    if entity_id:
        filters["entity_id"] = entity_id
    return query_logs(filters, current_user.tenant_id, db)
