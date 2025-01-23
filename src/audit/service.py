import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from src.audit.models import AuditLog


def log_event(
    entity_type: str,
    entity_id: uuid.UUID,
    action: str,
    before_state: dict | None,
    after_state: dict | None,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID | None,
    db: Session,
) -> None:
    entry = AuditLog(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        user_id=user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        before_state=before_state,
        after_state=after_state,
        occurred_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    db.commit()


def query_logs(filters: dict, tenant_id: uuid.UUID, db: Session) -> list[AuditLog]:
    query = db.query(AuditLog).filter(AuditLog.tenant_id == tenant_id)

    if filters.get("entity_type"):
        query = query.filter(AuditLog.entity_type == filters["entity_type"])
    if filters.get("entity_id"):
        query = query.filter(AuditLog.entity_id == filters["entity_id"])

    return query.order_by(AuditLog.occurred_at.desc()).all()
