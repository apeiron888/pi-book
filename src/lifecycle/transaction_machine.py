from enum import Enum
from datetime import datetime, timezone

from src.lifecycle.state_machine import StateMachine, TransitionNotAllowed


class TransactionStatus(str, Enum):
    PENDING = "pending"
    POSTED = "posted"
    RECONCILED = "reconciled"
    DISPUTED = "disputed"
    VOIDED = "voided"


def _no_voided_before(entity, context: dict) -> bool:
    delay_hours = context.get("void_delay_hours", 24)
    if hasattr(entity, "posted_at") and entity.posted_at:
        if entity.posted_at.tzinfo is None:
            posted = entity.posted_at.replace(tzinfo=timezone.utc)
        else:
            posted = entity.posted_at
        elapsed = (datetime.now(timezone.utc) - posted).total_seconds()
        return elapsed >= delay_hours * 3600
    return True


def _has_reason(entity, context: dict) -> bool:
    return bool(context.get("reason"))


def _record_timestamp(entity, from_state, to_state, context):
    now = datetime.now(timezone.utc)
    if to_state == TransactionStatus.VOIDED:
        entity.voided_at = now


def _dispute_recorded(entity, from_state, to_state, context):
    if to_state == TransactionStatus.DISPUTED:
        entity.disputed_at = datetime.now(timezone.utc)


TRANSACTION_STATES = list(TransactionStatus)

TRANSACTION_MACHINE = StateMachine(
    initial_state=TransactionStatus.PENDING,
    states=TRANSACTION_STATES,
)

TRANSACTION_MACHINE.allow_transition(TransactionStatus.PENDING, TransactionStatus.POSTED)
TRANSACTION_MACHINE.allow_transition(TransactionStatus.PENDING, TransactionStatus.VOIDED, guards=[_has_reason])

# INTENTIONAL BUG (Task 14): Missing guard - should verify balance before reconciling
TRANSACTION_MACHINE.allow_transition(TransactionStatus.POSTED, TransactionStatus.RECONCILED)

TRANSACTION_MACHINE.allow_transition(TransactionStatus.POSTED, TransactionStatus.DISPUTED, guards=[_has_reason])
TRANSACTION_MACHINE.allow_transition(TransactionStatus.POSTED, TransactionStatus.VOIDED, guards=[_no_voided_before, _has_reason])
TRANSACTION_MACHINE.allow_transition(TransactionStatus.RECONCILED, TransactionStatus.DISPUTED, guards=[_has_reason])
TRANSACTION_MACHINE.allow_transition(TransactionStatus.DISPUTED, TransactionStatus.POSTED)
TRANSACTION_MACHINE.allow_transition(TransactionStatus.DISPUTED, TransactionStatus.VOIDED, guards=[_has_reason])

TRANSACTION_MACHINE.add_action(TransactionStatus.PENDING, TransactionStatus.VOIDED, _record_timestamp)
TRANSACTION_MACHINE.add_action(TransactionStatus.POSTED, TransactionStatus.VOIDED, _record_timestamp)
TRANSACTION_MACHINE.add_action(TransactionStatus.DISPUTED, TransactionStatus.VOIDED, _record_timestamp)
TRANSACTION_MACHINE.add_action(TransactionStatus.POSTED, TransactionStatus.DISPUTED, _dispute_recorded)
TRANSACTION_MACHINE.add_action(TransactionStatus.RECONCILED, TransactionStatus.DISPUTED, _dispute_recorded)
