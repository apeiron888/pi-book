import uuid
from datetime import datetime

from pydantic import BaseModel


class AuditLogEntry(BaseModel):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    action: str
    before_state: dict | None
    after_state: dict | None
    occurred_at: datetime

    class Config:
        from_attributes = True


class AuditQueryFilter(BaseModel):
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
