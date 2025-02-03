import pytest
from src.lifecycle.transaction_machine import TRANSACTION_MACHINE, TransactionStatus, TransitionNotAllowed
from datetime import datetime, timezone, timedelta


class FakeTx:
    def __init__(self, status="pending"):
        self.id = "tx-test"
        self.status = status
        self.posted_at = datetime.now(timezone.utc)
        self.voided_at = None
        self.disputed_at = None
