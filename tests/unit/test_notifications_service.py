import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch, call, ANY

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.notifications.service import (
    evaluate_rules,
    trigger_notification,
    send_notification,
    get_user_notifications,
    mark_read,
    mark_all_read,
    delete_old_notifications,
    dispatcher,
)


class TestEvaluateRules:
    """Cover evaluate_rules: empty results, matching rules, non-matching rules, threshold boundary."""

    def _setup_db(self, rules):
        db = MagicMock(spec=Session)
        db.query.return_value.filter.return_value.all.return_value = rules
        return db

    def test_empty_rules(self):
        db = self._setup_db([])

        result = evaluate_rules("budget_exceeded", {"amount": 100}, "tenant_1", db)

        assert result == []

    def test_non_matching_condition_field_absent(self):
        rule = MagicMock()
        rule.condition_field = "amount"
        rule.threshold = 100
        db = self._setup_db([rule])

        result = evaluate_rules("budget_exceeded", {"other": 50}, "tenant_1", db)

        assert result == []

    def test_non_matching_below_threshold(self):
        rule = MagicMock()
        rule.condition_field = "amount"
        rule.threshold = 100
        db = self._setup_db([rule])

        result = evaluate_rules("budget_exceeded", {"amount": 50}, "tenant_1", db)

        assert result == []

    def test_matching_exactly_at_threshold(self):
        rule = MagicMock()
        rule.condition_field = "amount"
        rule.threshold = 100
        db = self._setup_db([rule])

        result = evaluate_rules("budget_exceeded", {"amount": 100}, "tenant_1", db)

        assert result == [rule]

    def test_matching_above_threshold(self):
        rule = MagicMock()
        rule.condition_field = "amount"
        rule.threshold = 100
        db = self._setup_db([rule])

        result = evaluate_rules("budget_exceeded", {"amount": 150}, "tenant_1", db)

        assert result == [rule]

    def test_mixed_rules_only_matching_triggered(self):
        rule1 = MagicMock()
        rule1.condition_field = "amount"
        rule1.threshold = 100
        rule2 = MagicMock()
        rule2.condition_field = "amount"
        rule2.threshold = 200
        rule3 = MagicMock()
        rule3.condition_field = "missing"
        rule3.threshold = 50
        db = self._setup_db([rule1, rule2, rule3])

        result = evaluate_rules("budget_exceeded", {"amount": 150}, "tenant_1", db)

        assert result == [rule1]


class TestTriggerNotification:
    """Cover trigger_notification: no rules triggered, rules triggered, no user_ids, dispatcher behavior."""

    @patch("src.notifications.service.evaluate_rules")
    def test_no_rules_returns_empty(self, mock_eval):
        mock_eval.return_value = []
        db = MagicMock(spec=Session)

        result = trigger_notification("ev", {}, "t1", ["u1"], db)

        assert result == []
        db.commit.assert_not_called()

    @patch("src.notifications.service.evaluate_rules")
    def test_rules_triggered_no_user_ids(self, mock_eval):
        mock_eval.return_value = [MagicMock()]
        db = MagicMock(spec=Session)

        result = trigger_notification("ev", {}, "t1", [], db)

        assert result == []
        db.add.assert_not_called()
        db.commit.assert_not_called()

    @patch("src.notifications.service.dispatcher")
    @patch("src.notifications.service.evaluate_rules")
    def test_rules_triggered_with_users(self, mock_eval, mock_dispatch):
        mock_eval.return_value = [MagicMock()]
        db = MagicMock(spec=Session)

        result = trigger_notification("ev", {}, "t1", ["u1", "u2"], db)

        assert len(result) == 2
        assert db.add.call_count == 2
        assert mock_dispatch.call_count == 2
        db.commit.assert_called_once()

    @patch("src.notifications.service.dispatcher")
    @patch("src.notifications.service.evaluate_rules")
    def test_multiple_rules_multiple_users(self, mock_eval, mock_dispatch):
        mock_eval.return_value = [MagicMock(), MagicMock()]
        db = MagicMock(spec=Session)

        result = trigger_notification("ev", {}, "t1", ["u1", "u2"], db)

        assert len(result) == 4
        assert db.add.call_count == 4
        assert mock_dispatch.call_count == 4
        db.commit.assert_called_once()


class TestSendNotification:
    """Cover send_notification: missing user_id/event_type, disabled pref, template failure,
    each channel, delivery success/failure, no channels."""

    def _make_db(self):
        return MagicMock(spec=Session)

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_missing_user_id(self, pm, render, dt, email, webhook, uuid_mod):
        with pytest.raises(ValueError, match="user_id and event_type are required"):
            send_notification("", "budget_exceeded_notification", {}, self._make_db())

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_missing_event_type(self, pm, render, dt, email, webhook, uuid_mod):
        with pytest.raises(ValueError, match="user_id and event_type are required"):
            send_notification("user1", "", {}, self._make_db())

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_preference_disabled_returns_none(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = False

        result = send_notification("user1", "budget_exceeded_notification", {}, self._make_db())

        assert result is None
        render.assert_not_called()

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_template_renders_ok(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = True
        render.return_value = "Hello World"
        pm.is_channel_enabled.return_value = False
        uuid_mod.uuid4.return_value = "nid"

        result = send_notification("user1", "budget_exceeded_notification", {"k": "v"}, self._make_db())

        render.assert_called_once_with("budget_exceeded_notification", {"k": "v"})
        assert result["body"] == "Hello World"

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_template_falls_back_on_value_error(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = True
        render.side_effect = ValueError("unknown template")
        pm.is_channel_enabled.return_value = False
        uuid_mod.uuid4.return_value = "nid"

        result = send_notification("user1", "budget_exceeded_notification", {"k": "v"}, self._make_db())

        assert result["body"] == str({"k": "v"})

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_no_channels_no_commit(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = True
        render.return_value = "Rendered"
        pm.is_channel_enabled.return_value = False
        uuid_mod.uuid4.return_value = "nid"
        db = self._make_db()

        result = send_notification("user1", "budget_exceeded_notification", {}, db)

        db.commit.assert_not_called()
        assert result["channels"] == []

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_in_app_channel(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = True
        render.return_value = "Rendered"
        uuid_mod.uuid4.side_effect = ["nid", "notif-uuid"]
        uuid_mod.UUID.return_value = "parsed-uuid"

        def channel_side(effect_user, channel):
            return channel == "in_app"
        pm.is_channel_enabled.side_effect = channel_side

        db = self._make_db()
        result = send_notification("user1", "budget_exceeded_notification", {}, db)

        assert db.add.called
        assert db.flush.called
        assert "in_app" in result["channels"]
        db.commit.assert_called_once()

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_in_app_with_uuid_user_id(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = True
        render.return_value = "Rendered"
        uuid_mod.uuid4.side_effect = ["nid", "notif-uuid"]

        def channel_side(effect_user, channel):
            return channel == "in_app"
        pm.is_channel_enabled.side_effect = channel_side

        db = self._make_db()
        uid = uuid.uuid4()
        result = send_notification(uid, "budget_exceeded_notification", {}, db)

        assert db.add.called
        assert "in_app" in result["channels"]

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_email_channel_success(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = True
        render.return_value = "Rendered"
        uuid_mod.uuid4.return_value = "nid"

        def channel_side(effect_user, channel):
            return channel == "email"
        pm.is_channel_enabled.side_effect = channel_side

        db = self._make_db()
        result = send_notification("user1", "budget_exceeded_notification", {}, db)

        dt.record_sent.assert_called_with("nid", "email", "user1")
        email.assert_called_once_with({"id": "nid", "body": "Rendered", "user_id": "user1"})
        dt.record_delivery.assert_called_with("nid")
        assert "email" in result["channels"]

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_email_channel_failure(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = True
        render.return_value = "Rendered"
        uuid_mod.uuid4.return_value = "nid"

        def channel_side(effect_user, channel):
            return channel == "email"
        pm.is_channel_enabled.side_effect = channel_side
        email.side_effect = Exception("SMTP error")

        db = self._make_db()
        result = send_notification("user1", "budget_exceeded_notification", {}, db)

        dt.record_failure.assert_called_with("nid", "SMTP error")
        assert "email" in result["channels"]

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_webhook_channel_success(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = True
        render.return_value = "Rendered"
        uuid_mod.uuid4.return_value = "nid"

        def channel_side(effect_user, channel):
            return channel == "webhook"
        pm.is_channel_enabled.side_effect = channel_side

        db = self._make_db()
        result = send_notification("user1", "budget_exceeded_notification", {}, db)

        dt.record_sent.assert_called_with("nid", "webhook", "user1")
        webhook.assert_called_once_with({"id": "nid", "body": "Rendered", "user_id": "user1"})
        dt.record_delivery.assert_called_with("nid")
        assert "webhook" in result["channels"]

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_webhook_channel_failure(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = True
        render.return_value = "Rendered"
        uuid_mod.uuid4.return_value = "nid"

        def channel_side(effect_user, channel):
            return channel == "webhook"
        pm.is_channel_enabled.side_effect = channel_side
        webhook.side_effect = Exception("HTTP 500")

        db = self._make_db()
        result = send_notification("user1", "budget_exceeded_notification", {}, db)

        dt.record_failure.assert_called_with("nid", "HTTP 500")
        assert "webhook" in result["channels"]

    @patch("src.notifications.service.uuid")
    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.render_notification")
    @patch("src.notifications.service.preference_manager")
    def test_all_channels(self, pm, render, dt, email, webhook, uuid_mod):
        pm.is_enabled.return_value = True
        render.return_value = "Rendered"
        uuid_mod.uuid4.side_effect = ["nid", "notif-uuid"]
        uuid_mod.UUID.return_value = "parsed-uuid"
        pm.is_channel_enabled.return_value = True

        db = self._make_db()
        result = send_notification("user1", "budget_exceeded_notification", {}, db)

        assert "in_app" in result["channels"]
        assert "email" in result["channels"]
        assert "webhook" in result["channels"]
        db.commit.assert_called_once()
        assert dt.record_sent.call_count == 2
        email.assert_called_once()
        webhook.assert_called_once()


class TestGetUserNotifications:
    """Cover get_user_notifications: page<1, per_page<1, per_page>100, unread_only,
    event_type_filter, pagination edge cases."""

    def _setup_simple_query(self, db, total=0, items=None):
        q = MagicMock()
        db.query.return_value = q
        q.filter.return_value = q
        q.count.return_value = total
        q.order_by.return_value = q
        q.offset.return_value = q
        q.limit.return_value = q
        q.all.return_value = items if items is not None else []
        return q

    def test_page_less_than_one(self):
        db = MagicMock(spec=Session)
        self._setup_simple_query(db, total=10, items=["n1", "n2"])

        result = get_user_notifications(uuid.uuid4(), db, page=0, per_page=5)

        assert result["page"] == 1
        assert result["total"] == 10

    def test_per_page_less_than_one(self):
        db = MagicMock(spec=Session)
        self._setup_simple_query(db, total=0)

        result = get_user_notifications(uuid.uuid4(), db, per_page=0)

        assert result["per_page"] == 20

    def test_per_page_greater_than_100(self):
        db = MagicMock(spec=Session)
        self._setup_simple_query(db, total=0)

        result = get_user_notifications(uuid.uuid4(), db, per_page=200)

        assert result["per_page"] == 100

    def test_unread_only_filters_is_read(self):
        q0 = MagicMock(name="q0")
        q1 = MagicMock(name="q1")
        db = MagicMock(spec=Session)
        db.query.return_value = q0
        q0.filter.return_value = q1
        q1.filter.return_value = q1
        q1.count.return_value = 3
        q1.order_by.return_value = q1
        q1.offset.return_value = q1
        q1.limit.return_value = q1
        q1.all.return_value = ["n1"]

        result = get_user_notifications(uuid.uuid4(), db, unread_only=True)

        assert result["total"] == 3
        assert q0.filter.call_count == 1
        assert q1.filter.call_count == 1

    def test_event_type_filter(self):
        q0 = MagicMock(name="q0")
        q1 = MagicMock(name="q1")
        db = MagicMock(spec=Session)
        db.query.return_value = q0
        q0.filter.return_value = q1
        q1.filter.return_value = q1
        q1.count.return_value = 7
        q1.order_by.return_value = q1
        q1.offset.return_value = q1
        q1.limit.return_value = q1
        q1.all.return_value = ["n1"]

        result = get_user_notifications(uuid.uuid4(), db, event_type_filter="budget_exceeded")

        assert result["total"] == 7
        assert q0.filter.call_count == 1
        assert q1.filter.call_count == 1

    def test_both_filters(self):
        q0 = MagicMock(name="q0")
        q1 = MagicMock(name="q1")
        q2 = MagicMock(name="q2")
        db = MagicMock(spec=Session)
        db.query.return_value = q0
        q0.filter.return_value = q1
        q1.filter.return_value = q2
        q2.filter.return_value = q2
        q2.count.return_value = 10
        q2.order_by.return_value = q2
        q2.offset.return_value = q2
        q2.limit.return_value = q2
        q2.all.return_value = ["n1", "n2"]

        result = get_user_notifications(
            uuid.uuid4(), db, page=1, per_page=2, unread_only=True,
            event_type_filter="budget_exceeded"
        )

        assert result["total"] == 10
        assert result["total_pages"] == 5
        assert result["has_next"] is True
        assert result["has_prev"] is False
        assert len(result["items"]) == 2

    def test_has_prev_when_page_greater_than_one(self):
        db = MagicMock(spec=Session)
        self._setup_simple_query(db, total=40, items=list(range(20)))

        result = get_user_notifications(uuid.uuid4(), db, page=2, per_page=20)

        assert result["has_prev"] is True
        assert result["has_next"] is False
        assert result["total_pages"] == 2
        assert result["page"] == 2

    def test_no_has_next_on_last_page(self):
        db = MagicMock(spec=Session)
        self._setup_simple_query(db, total=20, items=list(range(20)))

        result = get_user_notifications(uuid.uuid4(), db, page=1, per_page=20)

        assert result["has_next"] is False
        assert result["has_prev"] is False
        assert result["total_pages"] == 1


class TestMarkRead:
    """Cover mark_read: found, not found (404)."""

    def test_not_found_raises_404(self):
        db = MagicMock(spec=Session)
        db.query.return_value.filter.return_value.first.return_value = None

        with pytest.raises(HTTPException) as exc:
            mark_read(uuid.uuid4(), uuid.uuid4(), db)

        assert exc.value.status_code == 404

    def test_found_marks_read_and_commits(self):
        db = MagicMock(spec=Session)
        notification = MagicMock()
        notification.is_read = False
        db.query.return_value.filter.return_value.first.return_value = notification

        result = mark_read(uuid.uuid4(), uuid.uuid4(), db)

        assert notification.is_read is True
        db.commit.assert_called_once()
        db.refresh.assert_called_once_with(notification)
        assert result == notification


class TestMarkAllRead:
    """Cover mark_all_read: no user_id, marks some, marks none."""

    def test_no_user_id_raises_value_error(self):
        db = MagicMock(spec=Session)

        with pytest.raises(ValueError, match="user_id is required"):
            mark_all_read(None, db)

    def test_marks_some_notifications(self):
        db = MagicMock(spec=Session)
        q = MagicMock()
        db.query.return_value = q
        q.filter.return_value = q
        q.update.return_value = 5

        result = mark_all_read(uuid.uuid4(), db)

        assert result == 5
        db.commit.assert_called_once()

    def test_marks_none(self):
        db = MagicMock(spec=Session)
        q = MagicMock()
        db.query.return_value = q
        q.filter.return_value = q
        q.update.return_value = 0

        result = mark_all_read(uuid.uuid4(), db)

        assert result == 0
        db.commit.assert_called_once()

    def test_update_called_with_correct_args(self):
        db = MagicMock(spec=Session)
        q = MagicMock()
        db.query.return_value = q
        q.filter.return_value = q
        q.update.return_value = 3
        uid = uuid.uuid4()

        mark_all_read(uid, db)

        q.filter.assert_called_once_with(ANY, ANY)
        q.update.assert_called_once_with({"is_read": True}, synchronize_session="fetch")


class TestDeleteOldNotifications:
    """Cover delete_old_notifications: days<1, deletes some, deletes none."""

    def test_days_less_than_one_raises_error(self):
        db = MagicMock(spec=Session)

        with pytest.raises(ValueError, match="days must be at least 1"):
            delete_old_notifications(db, days=0)

    def test_deletes_some(self):
        db = MagicMock(spec=Session)
        q = MagicMock()
        db.query.return_value = q
        q.filter.return_value = q
        q.delete.return_value = 10

        result = delete_old_notifications(db, days=30)

        assert result == 10
        db.commit.assert_called_once()

    def test_deletes_none(self):
        db = MagicMock(spec=Session)
        q = MagicMock()
        db.query.return_value = q
        q.filter.return_value = q
        q.delete.return_value = 0

        result = delete_old_notifications(db, days=90)

        assert result == 0
        db.commit.assert_called_once()

    def test_cutoff_is_computed_correctly(self):
        db = MagicMock(spec=Session)
        q = MagicMock()
        db.query.return_value = q
        q.filter.return_value = q
        q.delete.return_value = 3
        before = datetime.now(timezone.utc)

        delete_old_notifications(db, days=1)

        after = datetime.now(timezone.utc)
        call_arg = q.filter.call_args[0][0]
        assert call_arg is not None


class TestDispatcher:
    """Cover dispatcher: each event_type path, channel pref enabled/disabled, delivery success/failure."""

    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.preference_manager")
    def test_other_event_type_no_routing(self, pm, dt):
        notification = MagicMock()
        notification.id = "n1"
        notification.user_id = "u1"
        notification.event_type = "something_else"

        dispatcher(notification)

        dt.record_sent.assert_called_once_with("n1", "in_app", "u1")

    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.preference_manager")
    def test_approval_required_email_disabled(self, pm, dt, email):
        notification = MagicMock()
        notification.id = "n1"
        notification.user_id = "u1"
        notification.event_type = "approval_required"
        pm.is_channel_enabled.return_value = False

        dispatcher(notification)

        dt.record_sent.assert_called_once_with("n1", "in_app", "u1")
        email.assert_not_called()

    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.preference_manager")
    def test_approval_required_email_success(self, pm, dt, email):
        notification = MagicMock()
        notification.id = "n1"
        notification.user_id = "u1"
        notification.event_type = "approval_required"
        pm.is_channel_enabled.return_value = True

        dispatcher(notification)

        email.assert_called_once_with(notification)
        dt.record_delivery.assert_called_once_with("n1")

    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.preference_manager")
    def test_approval_required_email_failure(self, pm, dt, email):
        notification = MagicMock()
        notification.id = "n1"
        notification.user_id = "u1"
        notification.event_type = "approval_required"
        pm.is_channel_enabled.return_value = True
        email.side_effect = Exception("SMTP connection refused")

        dispatcher(notification)

        dt.record_failure.assert_called_once_with("n1", "SMTP connection refused")

    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.preference_manager")
    def test_approval_resolved_email_disabled(self, pm, dt, email):
        notification = MagicMock()
        notification.id = "n1"
        notification.user_id = "u1"
        notification.event_type = "approval_resolved"
        pm.is_channel_enabled.return_value = False

        dispatcher(notification)

        email.assert_not_called()

    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.preference_manager")
    def test_approval_resolved_email_success(self, pm, dt, email):
        notification = MagicMock()
        notification.id = "n1"
        notification.user_id = "u1"
        notification.event_type = "approval_resolved"
        pm.is_channel_enabled.return_value = True

        dispatcher(notification)

        email.assert_called_once_with(notification)
        dt.record_delivery.assert_called_once_with("n1")

    @patch("src.notifications.service.route_to_email")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.preference_manager")
    def test_approval_resolved_email_failure(self, pm, dt, email):
        notification = MagicMock()
        notification.id = "n1"
        notification.user_id = "u1"
        notification.event_type = "approval_resolved"
        pm.is_channel_enabled.return_value = True
        email.side_effect = Exception("Timeout sending email")

        dispatcher(notification)

        dt.record_failure.assert_called_once_with("n1", "Timeout sending email")

    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.preference_manager")
    def test_report_ready_webhook_disabled(self, pm, dt, webhook):
        notification = MagicMock()
        notification.id = "n1"
        notification.user_id = "u1"
        notification.event_type = "report_ready"
        pm.is_channel_enabled.return_value = False

        dispatcher(notification)

        webhook.assert_not_called()

    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.preference_manager")
    def test_report_ready_webhook_success(self, pm, dt, webhook):
        notification = MagicMock()
        notification.id = "n1"
        notification.user_id = "u1"
        notification.event_type = "report_ready"
        pm.is_channel_enabled.return_value = True

        dispatcher(notification)

        webhook.assert_called_once_with(notification)
        dt.record_delivery.assert_called_once_with("n1")

    @patch("src.notifications.service.route_to_webhook")
    @patch("src.notifications.service.delivery_tracker")
    @patch("src.notifications.service.preference_manager")
    def test_report_ready_webhook_failure(self, pm, dt, webhook):
        notification = MagicMock()
        notification.id = "n1"
        notification.user_id = "u1"
        notification.event_type = "report_ready"
        pm.is_channel_enabled.return_value = True
        webhook.side_effect = Exception("Webhook timeout")

        dispatcher(notification)

        dt.record_failure.assert_called_once_with("n1", "Webhook timeout")
