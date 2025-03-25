import uuid
from datetime import datetime

from pydantic import BaseModel


class NotificationCreate(BaseModel):
    user_id: uuid.UUID
    event_type: str
    payload: dict


class RuleCreate(BaseModel):
    event_type: str
    condition_field: str
    threshold: float
    channel: str = "in_app"
    is_active: bool = True


class NotificationResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    event_type: str
    payload: dict
    is_read: bool
    created_at: datetime

    class Config:
        from_attributes = True
