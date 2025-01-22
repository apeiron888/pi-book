from datetime import datetime, date
from typing import Any

from sqlalchemy.orm import Session

from src.audit.models import AuditLog


class AuditRepository:
    def __init__(self, db: Session):
        self.db = db

    def query(
        self,
        tenant_id: Any = None,
        actor_id: Any = None,
        resource_type: str | None = None,
        action: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditLog]:
        q = self.db.query(AuditLog)

        if tenant_id:
            q = q.filter(AuditLog.tenant_id == tenant_id)
        if actor_id:
            q = q.filter(AuditLog.actor_id == actor_id)
        if resource_type:
            q = q.filter(AuditLog.resource_type == resource_type)
        if action:
            q = q.filter(AuditLog.action == action)
        if start_date:
            q = q.filter(AuditLog.created_at >= datetime.combine(start_date, datetime.min.time()))
        if end_date:
            q = q.filter(AuditLog.created_at <= datetime.combine(end_date, datetime.max.time()))

        return q.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit).all()

    def count(
        self,
        tenant_id: Any = None,
        actor_id: Any = None,
        resource_type: str | None = None,
        action: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int:
        q = self.db.query(AuditLog)
        if tenant_id:
            q = q.filter(AuditLog.tenant_id == tenant_id)
        if actor_id:
            q = q.filter(AuditLog.actor_id == actor_id)
        if resource_type:
            q = q.filter(AuditLog.resource_type == resource_type)
        if action:
            q = q.filter(AuditLog.action == action)
        if start_date:
            q = q.filter(AuditLog.created_at >= start_date)
        if end_date:
            q = q.filter(AuditLog.created_at <= end_date)
        return q.count()
