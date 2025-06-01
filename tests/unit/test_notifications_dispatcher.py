import pytest

from src.notifications.dispatcher import route_to_email, route_to_webhook


class TestRouteToEmail:
    def test_with_none(self):
        result = route_to_email(None)
        assert result is None

    def test_with_dict(self):
        result = route_to_email({"event": "test", "message": "hello"})
        assert result is None

    def test_with_object(self):
        class FakeNotification:
            def __init__(self):
                self.event_type = "alert"
                self.payload = {"msg": "test"}

        result = route_to_email(FakeNotification())
        assert result is None

    def test_with_empty_string(self):
        result = route_to_email("")
        assert result is None

    def test_with_list(self):
        result = route_to_email(["item1", "item2"])
        assert result is None

    def test_with_integer(self):
        result = route_to_email(42)
        assert result is None


class TestRouteToWebhook:
    def test_with_none(self):
        result = route_to_webhook(None)
        assert result is None

    def test_with_dict(self):
        result = route_to_webhook({"event": "test", "url": "https://example.com/hook"})
        assert result is None

    def test_with_object(self):
        class FakeNotification:
            def __init__(self):
                self.event_type = "webhook_test"
                self.payload = {"url": "https://example.com"}

        result = route_to_webhook(FakeNotification())
        assert result is None

    def test_with_empty_string(self):
        result = route_to_webhook("")
        assert result is None

    def test_with_list(self):
        result = route_to_webhook(["item1", "item2"])
        assert result is None

    def test_with_integer(self):
        result = route_to_webhook(99)
        assert result is None

    def test_with_boolean(self):
        result = route_to_webhook(True)
        assert result is None
        result = route_to_webhook(False)
        assert result is None
