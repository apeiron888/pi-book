import pytest
from src.notifications.template_engine import render_template, render_notification
from src.notifications.delivery_tracker import DeliveryTracker, DeliveryStatus
from src.notifications.preference_manager import PreferenceManager
from src.notifications.batcher import NotificationBatcher


class TestTemplateEngine:
    def test_render_simple(self):
        result = render_template("Hello {{name}}!", {"name": "World"})
        assert result == "Hello World!"

    def test_render_nested(self):
        result = render_template("{{user.name}} has {{user.balance}}", {
            "user": {"name": "Alice", "balance": 100},
        })
        assert result == "Alice has 100"

    def test_render_missing_variable(self):
        result = render_template("Hello {{missing}}!", {})
        assert result == "Hello !"

    def test_render_notification_known(self):
        result = render_notification("budget_exceeded", {
            "budget_name": "Q1 Marketing",
            "account_code": "100-200",
            "utilization_pct": "95",
        })
        assert "Q1 Marketing" in result
        assert "100-200" in result

    def test_render_notification_unknown(self):
        with pytest.raises(ValueError):
            render_notification("unknown_template", {})


class TestDeliveryTracker:
    def test_record_sent(self):
        dt = DeliveryTracker()
        record = dt.record_sent("n1", "email", "user@example.com")
        assert record.status == DeliveryStatus.SENT

    def test_record_delivery(self):
        dt = DeliveryTracker()
        dt.record_sent("n1", "email", "user@example.com")
        assert dt.record_delivery("n1") is True
        assert dt.get_status("n1") == DeliveryStatus.DELIVERED

    def test_record_failure(self):
        dt = DeliveryTracker()
        dt.record_sent("n1", "email", "user@example.com")
        assert dt.record_failure("n1", "connection error") is True
        assert dt.get_status("n1") == DeliveryStatus.FAILED

    def test_get_status_missing(self):
        dt = DeliveryTracker()
        assert dt.get_status("nonexistent") is None

    def test_count_by_status(self):
        dt = DeliveryTracker()
        dt.record_sent("n1", "email", "a@b.com")
        dt.record_sent("n2", "email", "c@d.com")
        dt.record_sent("n3", "email", "e@f.com")
        dt.record_delivery("n2")
        assert dt.count_by_status(DeliveryStatus.SENT) == 2
        assert dt.count_by_status(DeliveryStatus.DELIVERED) == 1


class TestPreferenceManager:
    def test_defaults_enabled(self):
        pm = PreferenceManager()
        assert pm.is_enabled("user1", "budget_alerts") is True

    def test_set_preference(self):
        pm = PreferenceManager()
        pm.set_preference("user1", "budget_alerts", False)
        assert pm.is_enabled("user1", "budget_alerts") is False

    def test_channel_enabled_by_default(self):
        pm = PreferenceManager()
        assert pm.is_channel_enabled("user1", "in_app") is True

    def test_set_channel(self):
        pm = PreferenceManager()
        pm.set_channel("user1", "email", False)
        assert pm.is_channel_enabled("user1", "email") is False


class TestBatcher:
    def test_add_to_batch(self):
        b = NotificationBatcher(window_minutes=5)
        b.add("user1", {"type": "alert"})
        assert b.get_pending_count("user1") == 1

    def test_flush(self):
        b = NotificationBatcher(window_minutes=5)
        b.add("user1", {"type": "alert"})
        batch = b.flush("user1")
        assert len(batch) == 1
        assert b.get_pending_count("user1") == 0

    def test_flush_all(self):
        b = NotificationBatcher(window_minutes=5)
        b.add("u1", {"type": "a"})
        b.add("u2", {"type": "b"})
        batches = b.flush_all()
        assert len(batches) == 2
