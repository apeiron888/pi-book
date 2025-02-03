import pytest
from datetime import datetime, timezone, timedelta

from src.lifecycle.transaction_machine import (
    TRANSACTION_MACHINE, TransactionStatus,
    TransitionNotAllowed,
)


class FakeTransaction:
    def __init__(self, status="pending", posted_at=None):
        self.id = "tx-1"
        self.status = status
        self.posted_at = posted_at or datetime.now(timezone.utc)
        self.voided_at = None
        self.disputed_at = None


class TestTransactionMachine:
    def test_pending_to_posted(self):
        tx = FakeTransaction("pending")
        result = TRANSACTION_MACHINE.transition(tx, TransactionStatus.PENDING, TransactionStatus.POSTED)
        assert result.status == "posted"

    def test_pending_to_voided_with_reason(self):
        tx = FakeTransaction("pending")
        result = TRANSACTION_MACHINE.transition(
            tx, TransactionStatus.PENDING, TransactionStatus.VOIDED,
            {"reason": "Cancelled by user"},
        )
        assert result.status == "voided"
        assert tx.voided_at is not None

    def test_pending_to_voided_without_reason_fails(self):
        tx = FakeTransaction("pending")
        with pytest.raises(TransitionNotAllowed) as exc:
            TRANSACTION_MACHINE.transition(tx, TransactionStatus.PENDING, TransactionStatus.VOIDED, {})
        assert len(exc.value.failed_guards) > 0

    def test_posted_to_voided_after_delay(self):
        old = datetime.now(timezone.utc) - timedelta(hours=48)
        tx = FakeTransaction("posted", posted_at=old)
        result = TRANSACTION_MACHINE.transition(
            tx, TransactionStatus.POSTED, TransactionStatus.VOIDED,
            {"reason": "Error correction", "void_delay_hours": 24},
        )
        assert result.status == "voided"

    def test_posted_to_voided_too_soon_fails(self):
        recent = datetime.now(timezone.utc) - timedelta(hours=1)
        tx = FakeTransaction("posted", posted_at=recent)
        with pytest.raises(TransitionNotAllowed):
            TRANSACTION_MACHINE.transition(
                tx, TransactionStatus.POSTED, TransactionStatus.VOIDED,
                {"reason": "Too soon", "void_delay_hours": 24},
            )

    def test_posted_to_disputed(self):
        tx = FakeTransaction("posted")
        result = TRANSACTION_MACHINE.transition(
            tx, TransactionStatus.POSTED, TransactionStatus.DISPUTED,
            {"reason": "Customer dispute"},
        )
        assert result.status == "disputed"
        assert tx.disputed_at is not None

    def test_disputed_back_to_posted(self):
        tx = FakeTransaction("disputed")
        result = TRANSACTION_MACHINE.transition(tx, TransactionStatus.DISPUTED, TransactionStatus.POSTED)
        assert result.status == "posted"

    def test_voided_is_terminal(self):
        tx = FakeTransaction("voided")
        with pytest.raises(TransitionNotAllowed):
            TRANSACTION_MACHINE.transition(tx, TransactionStatus.VOIDED, TransactionStatus.POSTED)

    def test_illegal_transition(self):
        tx = FakeTransaction("pending")
        with pytest.raises(TransitionNotAllowed):
            TRANSACTION_MACHINE.transition(tx, TransactionStatus.PENDING, TransactionStatus.RECONCILED)
