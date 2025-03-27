import uuid

from src.notifications.models import NotificationRule, Notification
from src.notifications.service import evaluate_rules, trigger_notification, mark_read


def test_evaluate_rules_no_match(db, make_tenant):
    tenant = make_tenant()
    rule = NotificationRule(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        event_type="budget_alert",
        condition_field="utilization_pct",
        threshold=0.80,
        channel="in_app",
        is_active=True,
    )
    db.add(rule)
    db.commit()

    triggered = evaluate_rules("budget_alert", {"utilization_pct": 0.50}, tenant.id, db)
    assert triggered == []


def test_evaluate_rules_match(db, make_tenant):
    tenant = make_tenant()
    rule = NotificationRule(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        event_type="budget_alert",
        condition_field="utilization_pct",
        threshold=0.80,
        channel="in_app",
        is_active=True,
    )
    db.add(rule)
    db.commit()

    triggered = evaluate_rules("budget_alert", {"utilization_pct": 0.90}, tenant.id, db)
    assert len(triggered) == 1


def test_mark_read(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    notification = Notification(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        user_id=user.id,
        event_type="test",
        payload={"msg": "hello"},
        is_read=False,
    )
    db.add(notification)
    db.commit()
    db.refresh(notification)

    result = mark_read(notification.id, user.id, db)
    assert result.is_read is True


def test_mark_read_wrong_user_404(db, make_tenant, make_user):
    tenant = make_tenant()
    user1 = make_user(tenant_id=tenant.id, email="u1@test.com")
    user2 = make_user(tenant_id=tenant.id, email="u2@test.com")
    notification = Notification(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        user_id=user1.id,
        event_type="test",
        payload={},
        is_read=False,
    )
    db.add(notification)
    db.commit()

    from fastapi import HTTPException
    import pytest
    with pytest.raises(HTTPException) as exc:
        mark_read(notification.id, user2.id, db)
    assert exc.value.status_code == 404
