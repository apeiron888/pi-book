import pytest
from src.audit.event_bus import EventBus
from src.audit.event_types import Event, TransactionCreated, TransactionVoided, AccountCreated, PeriodClosed
from src.audit.diff_engine import DiffEngine


class TestEventBus:
    def test_subscribe_and_emit(self):
        bus = EventBus()
        received = []

        def handler(event):
            received.append(event)

        bus.subscribe("test.event", handler)
        bus.emit(Event("test.event", data={"key": "val"}))

        assert len(received) == 1
        assert received[0].event_type == "test.event"
        assert received[0].data["key"] == "val"

    def test_subscribe_all(self):
        bus = EventBus()
        received = []

        def handler(event):
            received.append(event.event_type)

        bus.subscribe_all(handler)
        bus.emit(Event("type.a"))
        bus.emit(Event("type.b"))

        assert "type.a" in received
        assert "type.b" in received

    def test_unsubscribe(self):
        bus = EventBus()
        calls = []

        def handler(event):
            calls.append(1)

        bus.subscribe("test", handler)
        bus.unsubscribe("test", handler)
        bus.emit(Event("test"))
        assert len(calls) == 0

    def test_priority_ordering(self):
        bus = EventBus()
        order = []

        bus.subscribe("test", lambda e: order.append("second"), priority=1)
        bus.subscribe("test", lambda e: order.append("first"), priority=0)
        bus.emit(Event("test"))

        assert order == ["first", "second"]

    def test_dead_letter_on_error(self):
        bus = EventBus()

        def failing_handler(event):
            raise ValueError("handler failed")

        bus.subscribe("test", failing_handler)
        bus.emit(Event("test"))

        assert len(bus.dead_letters) == 1
        assert "handler failed" in bus.dead_letters[0]["error"]


class TestEventTypes:
    def test_transaction_created(self):
        event = TransactionCreated(
            transaction_id="tx-1", account_id="acc-1",
            amount=100, entry_type="debit",
        )
        assert event.event_type == "transaction.created"
        assert event.data["transaction_id"] == "tx-1"

    def test_transaction_voided(self):
        event = TransactionVoided(transaction_id="tx-1", reason="mistake")
        assert event.data["reason"] == "mistake"

    def test_account_created(self):
        event = AccountCreated(account_id="a-1", account_code="100", account_type="asset")
        assert event.event_type == "account.created"

    def test_period_closed(self):
        event = PeriodClosed(period_id="p-1", label="Jan 2025")
        assert event.data["label"] == "Jan 2025"

    def test_to_dict(self):
        event = Event("custom", data={"key": "val"})
        d = event.to_dict()
        assert d["event_type"] == "custom"
        assert d["data"]["key"] == "val"


class TestDiffEngine:
    def test_both_none(self):
        diff = DiffEngine().compute(None, None)
        assert diff == {}

    def test_before_none(self):
        diff = DiffEngine().compute(None, {"status": "active"})
        assert diff["status"]["from"] is None
        assert diff["status"]["to"] == "active"

    def test_after_none(self):
        diff = DiffEngine().compute({"status": "active"}, None)
        assert diff["status"]["from"] == "active"
        assert diff["status"]["to"] is None

    def test_no_change(self):
        diff = DiffEngine().compute({"a": 1, "b": 2}, {"a": 1, "b": 2})
        assert diff == {}

    def test_field_changed(self):
        diff = DiffEngine().compute({"status": "pending"}, {"status": "posted"})
        assert diff["status"]["from"] == "pending"
        assert diff["status"]["to"] == "posted"

    def test_multiple_changes(self):
        diff = DiffEngine().compute(
            {"a": 1, "b": 2, "c": 3},
            {"a": 1, "b": 99, "c": 3, "d": 4},
        )
        assert "b" in diff
        assert "d" in diff

    def test_summarize(self):
        diff = {"status": {"from": "pending", "to": "posted"}}
        summary = DiffEngine().summarize(diff)
        assert "status" in summary
        assert "pending" in summary
        assert "posted" in summary
