import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.notifications.delivery_tracker import DeliveryTracker, DeliveryStatus
from src.notifications.dispatcher import route_to_email, route_to_webhook
from src.notifications.models import Notification, NotificationRule
from src.notifications.preference_manager import PreferenceManager
from src.notifications.template_engine import render_notification

delivery_tracker = DeliveryTracker()
preference_manager = PreferenceManager()


def evaluate_rules(event_type: str, payload: dict, tenant_id, db):
    rules = (
        db.query(NotificationRule)
        .filter(
            NotificationRule.tenant_id == tenant_id,
            NotificationRule.event_type == event_type,
            NotificationRule.is_active == True,
        )
        .all()
    )

    triggered = []
    for rule in rules:
        condition_value = payload.get(rule.condition_field)
        if condition_value is not None and condition_value >= rule.threshold:
            triggered.append(rule)

    return triggered


def trigger_notification(event_type: str, payload: dict, tenant_id, user_ids, db):
    rules = evaluate_rules(event_type, payload, tenant_id, db)

    notifications = []
    for rule in rules:
        for user_id in user_ids:
            notification = Notification(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                user_id=user_id,
                event_type=event_type,
                payload=payload,
                is_read=False,
                created_at=datetime.now(timezone.utc),
            )
            db.add(notification)
            notifications.append(notification)
            dispatcher(notification)

    if notifications:
        db.commit()

    return notifications


def send_notification(user_id: str, event_type: str, context: dict, db: Session) -> dict | None:
    if not user_id or not event_type:
        raise ValueError("user_id and event_type are required")

    preference_key = event_type.replace("_notification", "").replace("_alert", "") + "_notifications"
    if not preference_manager.is_enabled(user_id, preference_key):
        return None

    try:
        rendered_body = render_notification(event_type, context)
    except ValueError:
        rendered_body = str(context)

    notification_id = str(uuid.uuid4())
    channels = []

    if preference_manager.is_channel_enabled(user_id, "in_app"):
        notification = Notification(
            id=uuid.uuid4(),
            user_id=uuid.UUID(user_id) if isinstance(user_id, str) else user_id,
            event_type=event_type,
            payload=context,
            is_read=False,
            created_at=datetime.now(timezone.utc),
        )
        db.add(notification)
        db.flush()
        channels.append("in_app")

    if preference_manager.is_channel_enabled(user_id, "email"):
        record = delivery_tracker.record_sent(notification_id, "email", user_id)
        try:
            route_to_email({"id": notification_id, "body": rendered_body, "user_id": user_id})
            delivery_tracker.record_delivery(notification_id)
        except Exception as exc:
            delivery_tracker.record_failure(notification_id, str(exc))
        channels.append("email")

    if preference_manager.is_channel_enabled(user_id, "webhook"):
        record = delivery_tracker.record_sent(notification_id, "webhook", user_id)
        try:
            route_to_webhook({"id": notification_id, "body": rendered_body, "user_id": user_id})
            delivery_tracker.record_delivery(notification_id)
        except Exception as exc:
            delivery_tracker.record_failure(notification_id, str(exc))
        channels.append("webhook")

    if channels:
        db.commit()

    return {"notification_id": notification_id, "channels": channels, "body": rendered_body}


def get_user_notifications(
    user_id: uuid.UUID,
    db: Session,
    page: int = 1,
    per_page: int = 20,
    unread_only: bool = False,
    event_type_filter: str | None = None,
):
    if page < 1:
        page = 1
    if per_page < 1:
        per_page = 20
    if per_page > 100:
        per_page = 100

    query = db.query(Notification).filter(Notification.user_id == user_id)

    if unread_only:
        query = query.filter(Notification.is_read == False)

    if event_type_filter:
        query = query.filter(Notification.event_type == event_type_filter)

    total = query.count()

    query = query.order_by(Notification.created_at.desc())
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


def mark_read(notification_id, user_id, db):
    notification = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == user_id)
        .first()
    )
    if notification is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

    notification.is_read = True
    db.commit()
    db.refresh(notification)
    return notification


def mark_all_read(user_id: uuid.UUID, db: Session) -> int:
    if not user_id:
        raise ValueError("user_id is required")

    result = (
        db.query(Notification)
        .filter(Notification.user_id == user_id, Notification.is_read == False)
        .update({"is_read": True}, synchronize_session="fetch")
    )
    db.commit()
    return result


def delete_old_notifications(db: Session, days: int = 90) -> int:
    if days < 1:
        raise ValueError("days must be at least 1")

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    result = (
        db.query(Notification)
        .filter(Notification.created_at < cutoff)
        .delete(synchronize_session="fetch")
    )
    db.commit()
    return result


def dispatcher(notification):
    delivery_tracker.record_sent(str(notification.id), "in_app", str(notification.user_id))

    if notification.event_type in ("approval_required", "approval_resolved"):
        if preference_manager.is_channel_enabled(str(notification.user_id), "email"):
            try:
                route_to_email(notification)
                delivery_tracker.record_delivery(str(notification.id))
            except Exception as exc:
                delivery_tracker.record_failure(str(notification.id), str(exc))
    elif notification.event_type == "report_ready":
        if preference_manager.is_channel_enabled(str(notification.user_id), "webhook"):
            try:
                route_to_webhook(notification)
                delivery_tracker.record_delivery(str(notification.id))
            except Exception as exc:
                delivery_tracker.record_failure(str(notification.id), str(exc))
