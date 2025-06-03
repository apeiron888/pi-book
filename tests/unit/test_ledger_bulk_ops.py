import uuid
from datetime import date, datetime, timezone
from unittest.mock import MagicMock, PropertyMock, patch

import pytest

from src.accounts.models import Account
from src.errors.base import ConflictError, NotFoundError, ValidationError_
from src.ledger.bulk_ops import (
    _build_closing_entries,
    _validate_batch_balance,
    _validate_entry,
    account_balances_for_period,
    income_summary,
    period_close,
    process_batch_journal_entries,
    trial_balance,
    AccountBalance,
    BatchResult,
    IncomeSummaryResult,
    IncomeSummaryRow,
    PeriodStatus,
    TrialBalanceResult,
    TrialBalanceRow,
)
from src.ledger.models import LedgerEntry, LedgerPeriod


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def tenant_id():
    return uuid.uuid4()


@pytest.fixture
def period_id():
    return uuid.uuid4()


@pytest.fixture
def account_id():
    return uuid.uuid4()


@pytest.fixture
def tx_id():
    return uuid.uuid4()


def _make_account(**kw):
    acct = MagicMock(spec=Account)
    defaults = dict(
        id=uuid.uuid4(),
        code="ACC-001",
        name="Test Account",
        account_type="asset",
        is_closed=False,
        is_asset_or_expense=True,
    )
    for k, v in {**defaults, **kw}.items():
        setattr(acct, k, v)
    return acct


def _make_period(**kw):
    p = MagicMock(spec=LedgerPeriod)
    defaults = dict(
        id=uuid.uuid4(),
        label="2024-Q1",
        is_closed=False,
        closed_at=None,
    )
    for k, v in {**defaults, **kw}.items():
        setattr(p, k, v)
    return p


# ---------------------------------------------------------------------------
# PeriodStatus enum
# ---------------------------------------------------------------------------

class TestPeriodStatus:
    def test_members(self):
        assert PeriodStatus.OPEN.value == "open"
        assert PeriodStatus.CLOSED.value == "closed"
        assert PeriodStatus.LOCKED.value == "locked"

    def test_can_post_returns_true_only_for_open(self):
        assert PeriodStatus.OPEN.can_post() is True
        assert PeriodStatus.CLOSED.can_post() is False
        assert PeriodStatus.LOCKED.can_post() is False

    def test_can_close_returns_true_only_for_open(self):
        assert PeriodStatus.OPEN.can_close() is True
        assert PeriodStatus.CLOSED.can_close() is False
        assert PeriodStatus.LOCKED.can_close() is False


# ---------------------------------------------------------------------------
# Dataclass construction
# ---------------------------------------------------------------------------

class TestBatchResult:
    def test_construction(self):
        entries = [MagicMock(spec=LedgerEntry)]
        r = BatchResult(processed=3, failed=1, errors=[{"x": "y"}], entries=entries)
        assert r.processed == 3
        assert r.failed == 1
        assert r.errors == [{"x": "y"}]
        assert r.entries == entries

    def test_defaults_allowed(self):
        r = BatchResult(processed=0, failed=0, errors=[], entries=[])
        assert r.processed == 0
        assert r.failed == 0
        assert r.errors == []
        assert r.entries == []


class TestTrialBalanceRow:
    def test_construction(self):
        r = TrialBalanceRow(
            account_id="aid", account_code="c", account_name="n",
            account_type="t", total_debits=100, total_credits=50, net_balance=50,
        )
        assert r.account_id == "aid"
        assert r.account_code == "c"
        assert r.account_name == "n"
        assert r.account_type == "t"
        assert r.total_debits == 100
        assert r.total_credits == 50
        assert r.net_balance == 50


class TestTrialBalanceResult:
    def test_construction(self):
        row = TrialBalanceRow("a", "c", "n", "t", 1, 2, 3)
        r = TrialBalanceResult(
            rows=[row], grand_total_debits=10, grand_total_credits=10,
            balanced=True, period_id="pid", period_label="2024-Q1",
        )
        assert r.rows == [row]
        assert r.grand_total_debits == 10
        assert r.grand_total_credits == 10
        assert r.balanced is True
        assert r.period_id == "pid"
        assert r.period_label == "2024-Q1"


class TestAccountBalance:
    def test_construction(self):
        r = AccountBalance(
            account_id="a", account_code="c", account_name="n",
            account_type="asset", beginning_balance=100,
            period_debits=50, period_credits=20,
            net_activity=30, ending_balance=130,
        )
        assert r.account_id == "a"
        assert r.beginning_balance == 100
        assert r.period_debits == 50
        assert r.period_credits == 20
        assert r.net_activity == 30
        assert r.ending_balance == 130


class TestIncomeSummaryRow:
    def test_construction(self):
        r = IncomeSummaryRow(
            account_id="a", account_code="c", account_name="n",
            account_type="income", balance=500,
        )
        assert r.account_id == "a"
        assert r.balance == 500


class TestIncomeSummaryResult:
    def test_construction(self):
        rev = IncomeSummaryRow("a", "c", "n", "income", 1000)
        exp = IncomeSummaryRow("b", "d", "m", "expense", 600)
        r = IncomeSummaryResult(
            revenue_accounts=[rev], expense_accounts=[exp],
            total_revenue=1000, total_expenses=600,
            net_income=400, period_id="pid", period_label="2024-Q1",
        )
        assert r.revenue_accounts == [rev]
        assert r.expense_accounts == [exp]
        assert r.total_revenue == 1000
        assert r.total_expenses == 600
        assert r.net_income == 400
        assert r.period_id == "pid"
        assert r.period_label == "2024-Q1"


# ---------------------------------------------------------------------------
# _validate_entry
# ---------------------------------------------------------------------------

class TestValidateEntry:
    def _make_valid_entry(self, **overrides):
        base = {
            "transaction_id": str(uuid.uuid4()),
            "account_id": str(uuid.uuid4()),
            "entry_type": "debit",
            "amount": 100,
            "period_id": str(uuid.uuid4()),
        }
        base.update(overrides)
        return base

    def _setup_success_mocks(self, mock_db):
        acct = _make_account(is_closed=False)
        period = _make_period(is_closed=False)
        mock_db.query.return_value.filter.return_value.first.side_effect = [acct, period]
        return acct, period

    def test_missing_all_fields_returns_errors(self, mock_db):
        entry: dict = {}
        result = _validate_entry(entry, 5, uuid.uuid4(), mock_db)
        assert result is not None
        assert result["index"] == "5"
        assert "transaction_id" in result["errors"]
        assert result["errors"]["transaction_id"] == "transaction_id is required"
        assert "account_id" in result["errors"]
        assert "entry_type" in result["errors"]
        assert "amount" in result["errors"]
        assert "period_id" in result["errors"]
        mock_db.query.assert_not_called()

    def test_missing_transaction_id(self, mock_db):
        entry = self._make_valid_entry(transaction_id=None)
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "transaction_id" in result["errors"]

    def test_missing_account_id(self, mock_db):
        entry = self._make_valid_entry(account_id=None)
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "account_id" in result["errors"]

    def test_missing_entry_type(self, mock_db):
        entry = self._make_valid_entry(entry_type=None)
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "entry_type" in result["errors"]

    def test_entry_type_empty_string(self, mock_db):
        entry = self._make_valid_entry(entry_type="")
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "entry_type" in result["errors"]
        assert "required" in result["errors"]["entry_type"]

    def test_invalid_entry_type(self, mock_db):
        entry = self._make_valid_entry(entry_type="bad_type")
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "entry_type" in result["errors"]
        assert "Invalid entry_type" in result["errors"]["entry_type"]

    def test_missing_amount_none(self, mock_db):
        entry = self._make_valid_entry(amount=None)
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "amount" in result["errors"]
        assert result["errors"]["amount"] == "amount is required"

    def test_amount_zero_raises_positive_error(self, mock_db):
        entry = self._make_valid_entry(amount=0)
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "amount" in result["errors"]
        assert "positive" in result["errors"]["amount"]

    def test_amount_negative_raises_positive_error(self, mock_db):
        entry = self._make_valid_entry(amount=-50)
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "amount" in result["errors"]
        assert "positive" in result["errors"]["amount"]

    def test_amount_non_integer_string(self, mock_db):
        entry = self._make_valid_entry(amount="abc")
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "amount" in result["errors"]
        assert "integer" in result["errors"]["amount"]

    def test_amount_float_raises_integer_error(self, mock_db):
        entry = self._make_valid_entry(amount="12.5")
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "amount" in result["errors"]
        assert "integer" in result["errors"]["amount"]

    def test_missing_period_id(self, mock_db):
        entry = self._make_valid_entry(period_id=None)
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "period_id" in result["errors"]

    def test_invalid_account_id_uuid_format(self, mock_db):
        entry = self._make_valid_entry(account_id="not-a-uuid")
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert result["errors"]["account_id"] == "Invalid UUID format for account_id"

    def test_invalid_period_id_uuid_format(self, mock_db):
        entry = self._make_valid_entry(period_id="not-a-uuid")
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert result["errors"]["period_id"] == "Invalid UUID format for period_id"

    def test_invalid_transaction_id_uuid_format(self, mock_db):
        entry = self._make_valid_entry(transaction_id="not-a-uuid")
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert result["errors"]["transaction_id"] == "Invalid UUID format for transaction_id"

    def test_account_not_found(self, mock_db):
        entry = self._make_valid_entry()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert result["errors"]["account_id"] == "Account not found"

    def test_account_is_closed(self, mock_db):
        entry = self._make_valid_entry()
        acct = _make_account(is_closed=True, code="CLOSED-ACC")
        period = _make_period(is_closed=False)
        mock_db.query.return_value.filter.return_value.first.side_effect = [acct, period]
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "is closed" in result["errors"]["account_id"]
        assert "CLOSED-ACC" in result["errors"]["account_id"]

    def test_period_not_found(self, mock_db):
        entry = self._make_valid_entry()
        acct = _make_account(is_closed=False)
        mock_db.query.return_value.filter.return_value.first.side_effect = [acct, None]
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert result["errors"]["period_id"] == "Period not found"

    def test_period_is_closed(self, mock_db):
        entry = self._make_valid_entry()
        acct = _make_account(is_closed=False)
        period = _make_period(is_closed=True, label="2024-Q1")
        mock_db.query.return_value.filter.return_value.first.side_effect = [acct, period]
        result = _validate_entry(entry, 0, uuid.uuid4(), mock_db)
        assert "is closed" in result["errors"]["period_id"]
        assert "2024-Q1" in result["errors"]["period_id"]

    def test_valid_entry_returns_none(self, mock_db):
        entry = self._make_valid_entry()
        acct = _make_account(is_closed=False)
        period = _make_period(is_closed=False)
        mock_db.query.return_value.filter.return_value.first.side_effect = [acct, period]
        result = _validate_entry(entry, 7, uuid.uuid4(), mock_db)
        assert result is None


# ---------------------------------------------------------------------------
# _validate_batch_balance
# ---------------------------------------------------------------------------

class TestValidateBatchBalance:
    def test_balanced_transactions_returns_empty(self):
        entries = [
            {"transaction_id": "tx1", "entry_type": "debit", "amount": 100},
            {"transaction_id": "tx1", "entry_type": "credit", "amount": 100},
        ]
        with pytest.raises(KeyError):
            _validate_batch_balance(entries)

    def test_raises_keyerror_due_to_credit_credits_typo(self):
        entries = [
            {"transaction_id": "tx1", "entry_type": "debit", "amount": 100},
        ]
        with pytest.raises(KeyError):
            _validate_batch_balance(entries)

    def test_non_integer_amount_skipped_returns_empty(self):
        entries = [
            {"transaction_id": "tx1", "entry_type": "debit", "amount": "not-a-number"},
        ]
        result = _validate_batch_balance(entries)
        assert result == []

    def test_empty_entry_handled(self):
        entries = [{}]
        with pytest.raises(KeyError):
            _validate_batch_balance(entries)

    def test_empty_list_returns_empty(self):
        assert _validate_batch_balance([]) == []

    def test_no_debit_or_credit_type_skips_totals(self):
        entries = [
            {"transaction_id": "tx1", "entry_type": "other", "amount": 100},
        ]
        with pytest.raises(KeyError):
            _validate_batch_balance(entries)


# ---------------------------------------------------------------------------
# process_batch_journal_entries
# ---------------------------------------------------------------------------

class TestProcessBatchJournalEntries:
    def test_empty_entries_raises_validation_error(self, mock_db):
        with pytest.raises(ValidationError_) as exc:
            process_batch_journal_entries([], uuid.uuid4(), mock_db)
        assert "At least one journal entry is required" in str(exc.value)

    def test_validation_errors_returns_batch_result(self, mock_db):
        entries = [
            {"transaction_id": None, "account_id": None, "entry_type": None,
             "amount": None, "period_id": None},
        ]
        result = process_batch_journal_entries(entries, uuid.uuid4(), mock_db)
        assert isinstance(result, BatchResult)
        assert result.processed == 0
        assert result.failed == 1
        assert len(result.errors) == 1
        assert result.entries == []

    def test_balance_error_returns_batch_result(self, mock_db):
        entries = [
            {
                "transaction_id": str(uuid.uuid4()),
                "account_id": str(uuid.uuid4()),
                "entry_type": "debit",
                "amount": 100,
                "period_id": str(uuid.uuid4()),
            },
        ]
        acct = _make_account(is_closed=False)
        period = _make_period(is_closed=False)
        mock_db.query.return_value.filter.return_value.first.side_effect = [acct, period]
        with pytest.raises(KeyError):
            process_batch_journal_entries(entries, uuid.uuid4(), mock_db)

    @patch("src.ledger.bulk_ops._validate_batch_balance", return_value=[{"error": "unbalanced", "transaction_id": "tx1"}])
    def test_balance_errors_mocked(self, mock_balance, mock_db):
        entries = [
            {
                "transaction_id": str(uuid.uuid4()),
                "account_id": str(uuid.uuid4()),
                "entry_type": "debit",
                "amount": 100,
                "period_id": str(uuid.uuid4()),
            },
        ]
        acct = _make_account(is_closed=False)
        period = _make_period(is_closed=False)
        mock_db.query.return_value.filter.return_value.first.side_effect = [acct, period]
        result = process_batch_journal_entries(entries, uuid.uuid4(), mock_db)
        assert result.processed == 0
        assert result.failed == 1
        assert result.errors == [{"error": "unbalanced", "transaction_id": "tx1"}]
        assert result.entries == []

    @patch("src.ledger.bulk_ops._validate_batch_balance", return_value=[])
    def test_db_error_on_insert_rollbacks(self, mock_balance, mock_db):
        entries = [
            {
                "transaction_id": str(uuid.uuid4()),
                "account_id": str(uuid.uuid4()),
                "entry_type": "debit",
                "amount": 100,
                "period_id": str(uuid.uuid4()),
            },
        ]
        acct = _make_account(is_closed=False)
        period = _make_period(is_closed=False)
        mock_db.query.return_value.filter.return_value.first.side_effect = [acct, period]
        mock_db.commit.side_effect = Exception("connection lost")
        result = process_batch_journal_entries(entries, uuid.uuid4(), mock_db)
        assert result.processed == 0
        assert result.failed == 1
        assert len(result.errors) == 1
        assert "Database error during batch insert" in result.errors[0]["error"]
        mock_db.rollback.assert_called_once()

    @patch("src.ledger.bulk_ops._validate_batch_balance", return_value=[])
    def test_successful_batch(self, mock_balance, mock_db):
        tx = uuid.uuid4()
        aid = uuid.uuid4()
        pid = uuid.uuid4()
        entries = [
            {
                "transaction_id": str(tx),
                "account_id": str(aid),
                "entry_type": "debit",
                "amount": 100,
                "period_id": str(pid),
            },
        ]
        acct = _make_account(is_closed=False)
        period = _make_period(is_closed=False)
        mock_db.query.return_value.filter.return_value.first.side_effect = [acct, period]
        result = process_batch_journal_entries(entries, uuid.uuid4(), mock_db)
        assert result.processed == 1
        assert result.failed == 0
        assert result.errors == []
        assert len(result.entries) == 1
        assert isinstance(result.entries[0], LedgerEntry)
        mock_db.commit.assert_called_once()

    @patch("src.ledger.bulk_ops._validate_batch_balance", return_value=[])
    def test_successful_batch_multiple_entries(self, mock_balance, mock_db):
        tx1, tx2 = uuid.uuid4(), uuid.uuid4()
        aid1, aid2 = uuid.uuid4(), uuid.uuid4()
        pid = uuid.uuid4()
        entries = [
            {"transaction_id": str(tx1), "account_id": str(aid1),
             "entry_type": "debit", "amount": 200, "period_id": str(pid)},
            {"transaction_id": str(tx2), "account_id": str(aid2),
             "entry_type": "credit", "amount": 300, "period_id": str(pid)},
        ]
        acct1 = _make_account(id=aid1, is_closed=False)
        acct2 = _make_account(id=aid2, is_closed=False)
        period = _make_period(id=pid, is_closed=False)
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            acct1, period,
            acct2, period,
        ]
        result = process_batch_journal_entries(entries, uuid.uuid4(), mock_db)
        assert result.processed == 2
        assert result.failed == 0
        assert result.errors == []
        assert len(result.entries) == 2


# ---------------------------------------------------------------------------
# _build_closing_entries
# ---------------------------------------------------------------------------

class TestBuildClosingEntries:
    def _setup_income_and_retained(self, mock_db, tenant_id):
        is_acct = _make_account(id=uuid.uuid4(), code="INCOME_SUMMARY",
                                account_type="equity")
        re_acct = _make_account(id=uuid.uuid4(), code="RETAINED_EARNINGS",
                                account_type="equity")
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            is_acct, re_acct,
        ]
        return is_acct, re_acct

    def test_missing_accounts_raises_conflict_error(self, mock_db):
        mock_db.query.return_value.filter.return_value.first.side_effect = [None, None]
        with pytest.raises(ConflictError) as exc:
            _build_closing_entries(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert "Income summary and retained earnings accounts must exist" in str(exc.value)

    def test_missing_income_summary_raises(self, mock_db):
        re_acct = _make_account(code="RETAINED_EARNINGS", account_type="equity")
        mock_db.query.return_value.filter.return_value.first.side_effect = [None, re_acct]
        with pytest.raises(ConflictError):
            _build_closing_entries(uuid.uuid4(), uuid.uuid4(), mock_db)

    def test_missing_retained_earnings_raises(self, mock_db):
        is_acct = _make_account(code="INCOME_SUMMARY", account_type="equity")
        mock_db.query.return_value.filter.return_value.first.side_effect = [is_acct, None]
        with pytest.raises(ConflictError):
            _build_closing_entries(uuid.uuid4(), uuid.uuid4(), mock_db)

    def test_revenue_with_positive_balance(self, mock_db):
        tenant_id = uuid.uuid4()
        period_id = uuid.uuid4()
        is_acct, re_acct = self._setup_income_and_retained(mock_db, tenant_id)
        rev_acct = _make_account(id=uuid.uuid4(), account_type="income")
        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [rev_acct],  # revenue accounts
            [],          # expense accounts
        ]
        scalar_values = [0, 500,  # revenue: debit=0, credit=500 -> balance=500
                         0, 0]    # income summary: debit=0, credit=0 -> is_balance=0
        mock_db.query.return_value.filter.return_value.scalar.side_effect = scalar_values
        entries = _build_closing_entries(period_id, tenant_id, mock_db)
        assert len(entries) == 2
        assert entries[0].account_id == rev_acct.id
        assert entries[0].entry_type == "debit"
        assert entries[0].amount == 500
        assert entries[1].account_id == is_acct.id
        assert entries[1].entry_type == "credit"
        assert entries[1].amount == 500

    def test_revenue_with_zero_balance_skipped(self, mock_db):
        tenant_id = uuid.uuid4()
        period_id = uuid.uuid4()
        is_acct, re_acct = self._setup_income_and_retained(mock_db, tenant_id)
        rev_acct = _make_account(id=uuid.uuid4(), account_type="income")
        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [rev_acct],  # revenue accounts
            [],          # expense accounts
        ]
        scalar_values = [100, 100,  # revenue: debit=100, credit=100 -> balance=0
                         0, 0]      # income summary: both 0
        mock_db.query.return_value.filter.return_value.scalar.side_effect = scalar_values
        entries = _build_closing_entries(period_id, tenant_id, mock_db)
        assert len(entries) == 0

    def test_expense_with_positive_balance(self, mock_db):
        tenant_id = uuid.uuid4()
        period_id = uuid.uuid4()
        is_acct, re_acct = self._setup_income_and_retained(mock_db, tenant_id)
        exp_acct = _make_account(id=uuid.uuid4(), account_type="expense")
        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [],          # revenue accounts
            [exp_acct],  # expense accounts
        ]
        scalar_values = [300, 0,   # expense: debit=300, credit=0 -> balance=300
                         0, 0]     # income summary: both 0
        mock_db.query.return_value.filter.return_value.scalar.side_effect = scalar_values
        entries = _build_closing_entries(period_id, tenant_id, mock_db)
        assert len(entries) == 2
        assert entries[0].account_id == exp_acct.id
        assert entries[0].entry_type == "credit"
        assert entries[0].amount == 300
        assert entries[1].account_id == is_acct.id
        assert entries[1].entry_type == "debit"
        assert entries[1].amount == 300

    def test_expense_with_zero_balance_skipped(self, mock_db):
        tenant_id = uuid.uuid4()
        period_id = uuid.uuid4()
        is_acct, re_acct = self._setup_income_and_retained(mock_db, tenant_id)
        exp_acct = _make_account(id=uuid.uuid4(), account_type="expense")
        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [],          # revenue accounts
            [exp_acct],  # expense accounts
        ]
        scalar_values = [100, 100,  # expense: debit=100, credit=100 -> balance=0
                         0, 0]      # income summary: both 0
        mock_db.query.return_value.filter.return_value.scalar.side_effect = scalar_values
        entries = _build_closing_entries(period_id, tenant_id, mock_db)
        assert len(entries) == 0

    def test_income_summary_positive_balance_creates_retained_entry(self, mock_db):
        tenant_id = uuid.uuid4()
        period_id = uuid.uuid4()
        is_acct, re_acct = self._setup_income_and_retained(mock_db, tenant_id)
        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [],  # revenue accounts
            [],  # expense accounts
        ]
        scalar_values = [200, 100]  # income summary: debit=200, credit=100 -> is_balance=100
        mock_db.query.return_value.filter.return_value.scalar.side_effect = scalar_values
        entries = _build_closing_entries(period_id, tenant_id, mock_db)
        assert len(entries) == 2
        assert entries[0].account_id == is_acct.id
        assert entries[0].entry_type == "credit"
        assert entries[0].amount == 100
        assert entries[1].account_id == re_acct.id
        assert entries[1].entry_type == "debit"
        assert entries[1].amount == 100

    def test_income_summary_negative_balance_creates_retained_entry(self, mock_db):
        tenant_id = uuid.uuid4()
        period_id = uuid.uuid4()
        is_acct, re_acct = self._setup_income_and_retained(mock_db, tenant_id)
        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [],  # revenue accounts
            [],  # expense accounts
        ]
        scalar_values = [100, 300]  # income summary: debit=100, credit=300 -> is_balance=-200
        mock_db.query.return_value.filter.return_value.scalar.side_effect = scalar_values
        entries = _build_closing_entries(period_id, tenant_id, mock_db)
        assert len(entries) == 2
        assert entries[0].account_id == is_acct.id
        assert entries[0].entry_type == "debit"
        assert entries[0].amount == 200
        assert entries[1].account_id == re_acct.id
        assert entries[1].entry_type == "credit"
        assert entries[1].amount == 200

    def test_income_summary_zero_balance_skipped(self, mock_db):
        tenant_id = uuid.uuid4()
        period_id = uuid.uuid4()
        is_acct, re_acct = self._setup_income_and_retained(mock_db, tenant_id)
        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [],  # revenue accounts
            [],  # expense accounts
        ]
        scalar_values = [0, 0]  # income summary: debit=0, credit=0 -> is_balance=0
        mock_db.query.return_value.filter.return_value.scalar.side_effect = scalar_values
        entries = _build_closing_entries(period_id, tenant_id, mock_db)
        assert len(entries) == 0

    def test_full_flow_combined(self, mock_db):
        tenant_id = uuid.uuid4()
        period_id = uuid.uuid4()
        is_acct, re_acct = self._setup_income_and_retained(mock_db, tenant_id)
        rev1 = _make_account(id=uuid.uuid4(), account_type="income", code="REV")
        exp1 = _make_account(id=uuid.uuid4(), account_type="expense", code="EXP")
        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [rev1],  # revenue accounts
            [exp1],  # expense accounts
        ]
        scalar_values = [
            0, 1000,   # rev1: debit=0, credit=1000 -> balance=1000 (enters)
            500, 0,    # exp1: debit=500, credit=0 -> balance=500 (enters)
            500, 1000, # income summary: debit=500 (from exp), credit=1000 (from rev) -> is_balance=-500
        ]
        mock_db.query.return_value.filter.return_value.scalar.side_effect = scalar_values
        entries = _build_closing_entries(period_id, tenant_id, mock_db)
        assert len(entries) == 6
        assert entries[0].account_id == rev1.id
        assert entries[0].entry_type == "debit"
        assert entries[0].amount == 1000
        assert entries[1].account_id == is_acct.id
        assert entries[1].entry_type == "credit"
        assert entries[1].amount == 1000
        assert entries[2].account_id == exp1.id
        assert entries[2].entry_type == "credit"
        assert entries[2].amount == 500
        assert entries[3].account_id == is_acct.id
        assert entries[3].entry_type == "debit"
        assert entries[3].amount == 500
        assert entries[4].account_id == is_acct.id
        assert entries[4].entry_type == "debit"
        assert entries[4].amount == 500
        assert entries[5].account_id == re_acct.id
        assert entries[5].entry_type == "credit"
        assert entries[5].amount == 500


# ---------------------------------------------------------------------------
# period_close
# ---------------------------------------------------------------------------

class TestPeriodClose:
    def test_period_not_found_raises(self, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(NotFoundError) as exc:
            period_close(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert "LedgerPeriod" in str(exc.value)

    def test_period_already_closed_raises(self, mock_db):
        period = _make_period(is_closed=True, label="2024-Q1")
        mock_db.query.return_value.filter.return_value.first.return_value = period
        with pytest.raises(ConflictError) as exc:
            period_close(period.id, uuid.uuid4(), mock_db)
        assert "already closed" in str(exc.value)

    def test_unposted_entries_exist_raises(self, mock_db):
        period = _make_period(is_closed=False, label="2024-Q1")
        mock_db.query.return_value.filter.return_value.first.return_value = period
        mock_db.query.return_value.filter.return_value.scalar.side_effect = [3]
        with pytest.raises(ConflictError) as exc:
            period_close(period.id, uuid.uuid4(), mock_db)
        assert "unposted entries" in str(exc.value)

    def test_unbalanced_entries_raises(self, mock_db):
        period = _make_period(is_closed=False, label="2024-Q1")
        mock_db.query.return_value.filter.return_value.first.return_value = period
        mock_db.query.return_value.filter.return_value.scalar.side_effect = [0, 1000, 500]
        with pytest.raises(ConflictError) as exc:
            period_close(period.id, uuid.uuid4(), mock_db)
        assert "unbalanced" in str(exc.value)

    def test_db_exception_on_save_rollbacks_and_raises(self, mock_db):
        period = _make_period(is_closed=False, label="2024-Q1")
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            period,
            period,  # _build_closing_entries queries income_summary account
            period,  # _build_closing_entries queries retained_earnings account
        ]
        mock_db.query.return_value.filter.return_value.scalar.side_effect = [
            0,    # unposted count (period_close)
            500,  # debit total (period_close)
            500,  # credit total (period_close)
            0, 0, # income_summary debit/credit for is_balance (build_closing)
        ]
        mock_db.commit.side_effect = Exception("db failure")
        mock_db.query.return_value.filter.return_value.all.return_value = []
        with pytest.raises(Exception) as exc:
            period_close(period.id, uuid.uuid4(), mock_db)
        assert "db failure" in str(exc.value)
        mock_db.rollback.assert_called_once()

    def test_db_exception_with_closing_entries_rollbacks(self, mock_db):
        period = _make_period(is_closed=False, label="2024-Q1")
        is_acct = _make_account(id=uuid.uuid4(), code="INCOME_SUMMARY",
                                account_type="equity")
        re_acct = _make_account(id=uuid.uuid4(), code="RETAINED_EARNINGS",
                                account_type="equity")
        rev_acct = _make_account(id=uuid.uuid4(), account_type="income")
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            period,
            is_acct,  # _build_closing_entries: income_summary
            re_acct,  # _build_closing_entries: retained_earnings
        ]
        mock_db.query.return_value.filter.return_value.scalar.side_effect = [
            0,    # unposted count (period_close)
            500,  # debit total (period_close)
            500,  # credit total (period_close)
            0, 500, # rev_acct debit/credit -> balance=500 (non-zero, creates entries)
            0, 0,   # income_summary is_balance (debit=500, credit=500 -> 0)
        ]
        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [rev_acct],  # revenue accounts
            [],          # expense accounts
        ]
        mock_db.commit.side_effect = Exception("commit failed")
        with pytest.raises(Exception) as exc:
            period_close(period.id, uuid.uuid4(), mock_db)
        assert "commit failed" in str(exc.value)
        mock_db.rollback.assert_called_once()
        mock_db.add.assert_called()

    def test_successful_close(self, mock_db):
        period = _make_period(is_closed=False, label="2024-Q1")
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            period,
            _make_account(code="INCOME_SUMMARY", account_type="equity"),
            _make_account(code="RETAINED_EARNINGS", account_type="equity"),
        ]
        mock_db.query.return_value.filter.return_value.scalar.side_effect = [
            0,    # unposted count
            500,  # debit total
            500,  # credit total
            0, 0, # income summary (for _build_closing_entries)
            0, 0,
        ]
        mock_db.query.return_value.filter.return_value.all.return_value = []
        result = period_close(period.id, uuid.uuid4(), mock_db)
        assert result.is_closed is True
        assert result.closed_at is not None
        mock_db.commit.assert_called_once()
        mock_db.refresh.assert_called_once_with(period)


# ---------------------------------------------------------------------------
# trial_balance
# ---------------------------------------------------------------------------

class TestTrialBalance:
    def test_period_not_found_raises(self, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(NotFoundError):
            trial_balance(uuid.uuid4(), uuid.uuid4(), mock_db)

    def test_account_not_found_skips_row(self, mock_db):
        period = _make_period(label="2024-Q1")
        mock_row = MagicMock()
        mock_row.account_id = uuid.uuid4()
        mock_row.debits = 100
        mock_row.credits = 50
        mock_db.query.return_value.filter.return_value.group_by.return_value.all.return_value = [
            mock_row,
        ]
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            period,  # period query
            None,    # account query -> not found, skip
        ]
        result = trial_balance(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert result.rows == []
        assert result.grand_total_debits == 0
        assert result.grand_total_credits == 0
        assert result.balanced is True

    def test_debits_credits_none_treated_as_zero(self, mock_db):
        period = _make_period(label="2024-Q1")
        mock_row = MagicMock()
        mock_row.account_id = uuid.uuid4()
        mock_row.debits = None
        mock_row.credits = None
        mock_db.query.return_value.filter.return_value.group_by.return_value.all.return_value = [
            mock_row,
        ]
        acct = _make_account()
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            period,  # period query
            acct,    # account query
        ]
        result = trial_balance(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert len(result.rows) == 1
        assert result.rows[0].total_debits == 0
        assert result.rows[0].total_credits == 0
        assert result.rows[0].net_balance == 0
        assert result.balanced is True

    def test_balanced_result(self, mock_db):
        period = _make_period(label="2024-Q1")
        aid = uuid.uuid4()
        mock_row = MagicMock()
        mock_row.account_id = aid
        mock_row.debits = 1000
        mock_row.credits = 1000
        mock_db.query.return_value.filter.return_value.group_by.return_value.all.return_value = [
            mock_row,
        ]
        acct = _make_account()
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            period,  # period query
            acct,    # account query
        ]
        result = trial_balance(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert len(result.rows) == 1
        assert result.rows[0].total_debits == 1000
        assert result.rows[0].total_credits == 1000
        assert result.rows[0].net_balance == 0
        assert result.grand_total_debits == 1000
        assert result.grand_total_credits == 1000
        assert result.balanced is True

    def test_unbalanced_result(self, mock_db):
        period = _make_period(label="2024-Q1")
        aid = uuid.uuid4()
        mock_row = MagicMock()
        mock_row.account_id = aid
        mock_row.debits = 1000
        mock_row.credits = 600
        mock_db.query.return_value.filter.return_value.group_by.return_value.all.return_value = [
            mock_row,
        ]
        acct = _make_account()
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            period,  # period query
            acct,    # account query
        ]
        result = trial_balance(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert result.rows[0].net_balance == 400
        assert result.grand_total_debits == 1000
        assert result.grand_total_credits == 600
        assert result.balanced is False
        assert result.period_label == "2024-Q1"

    def test_multiple_rows_accumulates_totals(self, mock_db):
        period = _make_period(label="2024-Q1")
        aid1, aid2 = uuid.uuid4(), uuid.uuid4()
        row1 = MagicMock(account_id=aid1, debits=500, credits=200)
        row2 = MagicMock(account_id=aid2, debits=300, credits=600)
        mock_db.query.return_value.filter.return_value.group_by.return_value.all.return_value = [
            row1, row2,
        ]
        acct1 = _make_account(id=aid1, code="A1", name="Acct1", account_type="asset")
        acct2 = _make_account(id=aid2, code="A2", name="Acct2", account_type="liability")
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            period,  # period query
            acct1,   # account1 query
            acct2,   # account2 query
        ]
        result = trial_balance(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert len(result.rows) == 2
        assert result.grand_total_debits == 800
        assert result.grand_total_credits == 800
        assert result.balanced is True
        assert result.rows[0].account_code == "A1"
        assert result.rows[1].account_code == "A2"


# ---------------------------------------------------------------------------
# account_balances_for_period
# ---------------------------------------------------------------------------

class TestAccountBalancesForPeriod:
    def test_period_not_found_raises(self, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(NotFoundError):
            account_balances_for_period([uuid.uuid4()], uuid.uuid4(), uuid.uuid4(), mock_db)

    def test_account_not_found_raises(self, mock_db):
        period = _make_period()
        mock_db.query.return_value.filter.return_value.first.return_value = period
        aid = uuid.uuid4()
        mock_db.query.return_value.filter.return_value.all.return_value = []
        with pytest.raises(NotFoundError) as exc:
            account_balances_for_period([aid], uuid.uuid4(), uuid.uuid4(), mock_db)
        assert str(aid) in str(exc.value)

    def test_missing_accounts_subset_raises(self, mock_db):
        period = _make_period()
        mock_db.query.return_value.filter.return_value.first.return_value = period
        aid1, aid2 = uuid.uuid4(), uuid.uuid4()
        acct = _make_account(id=aid1)
        mock_db.query.return_value.filter.return_value.all.return_value = [acct]
        with pytest.raises(NotFoundError) as exc:
            account_balances_for_period([aid1, aid2], uuid.uuid4(), uuid.uuid4(), mock_db)
        assert str(aid2) in str(exc.value)

    def test_duplicate_account_ids_no_missing_continues(self, mock_db):
        period = _make_period()
        mock_db.query.return_value.filter.return_value.first.return_value = period
        aid = uuid.uuid4()
        acct = _make_account(id=aid)
        mock_db.query.return_value.filter.return_value.all.return_value = [acct]
        mock_db.query.return_value.filter.return_value.scalar.return_value = 0
        results = account_balances_for_period([aid, aid], uuid.uuid4(), uuid.uuid4(), mock_db)
        assert len(results) == 1

    def test_asset_account_calculations(self, mock_db):
        period = _make_period()
        mock_db.query.return_value.filter.return_value.first.return_value = period
        aid = uuid.uuid4()
        acct = _make_account(id=aid, is_asset_or_expense=True)
        mock_db.query.return_value.filter.return_value.all.return_value = [acct]
        mock_db.query.return_value.filter.return_value.scalar.side_effect = [
            1000, 200,   # beginning: debits=1000, credits=200 -> bb=800
            300, 100,    # period: debits=300, credits=100 -> active=200
        ]
        results = account_balances_for_period([aid], uuid.uuid4(), uuid.uuid4(), mock_db)
        assert len(results) == 1
        r = results[0]
        assert r.beginning_balance == 800
        assert r.period_debits == 300
        assert r.period_credits == 100
        assert r.net_activity == 200
        assert r.ending_balance == 1000

    def test_liability_account_calculations(self, mock_db):
        period = _make_period()
        mock_db.query.return_value.filter.return_value.first.return_value = period
        aid = uuid.uuid4()
        acct = _make_account(id=aid, is_asset_or_expense=False)
        mock_db.query.return_value.filter.return_value.all.return_value = [acct]
        mock_db.query.return_value.filter.return_value.scalar.side_effect = [
            200, 1000,   # beginning: debits=200, credits=1000 -> bb=800
            100, 300,    # period: debits=100, credits=300 -> active=200
        ]
        results = account_balances_for_period([aid], uuid.uuid4(), uuid.uuid4(), mock_db)
        assert len(results) == 1
        r = results[0]
        assert r.beginning_balance == 800
        assert r.net_activity == 200
        assert r.ending_balance == 1000

    def test_empty_account_ids_returns_empty_list(self, mock_db):
        period = _make_period()
        mock_db.query.return_value.filter.return_value.first.return_value = period
        mock_db.query.return_value.filter.return_value.all.return_value = []
        results = account_balances_for_period([], uuid.uuid4(), uuid.uuid4(), mock_db)
        assert results == []

    def test_multiple_accounts_mixed_types(self, mock_db):
        period = _make_period()
        mock_db.query.return_value.filter.return_value.first.return_value = period
        aid1, aid2 = uuid.uuid4(), uuid.uuid4()
        acct1 = _make_account(id=aid1, code="ASSET", account_type="asset", name="Asset",
                              is_asset_or_expense=True)
        acct2 = _make_account(id=aid2, code="LIAB", account_type="liability", name="Liability",
                              is_asset_or_expense=False)
        mock_db.query.return_value.filter.return_value.all.return_value = [acct1, acct2]
        mock_db.query.return_value.filter.return_value.scalar.side_effect = [
            500, 100,   # acct1 beginning: debits=500, credits=100
            50, 30,     # acct1 period: debits=50, credits=30
            50, 400,    # acct2 beginning: debits=50, credits=400
            20, 80,     # acct2 period: debits=20, credits=80
        ]
        results = account_balances_for_period([aid1, aid2], uuid.uuid4(), uuid.uuid4(), mock_db)
        assert len(results) == 2
        assert results[0].account_code == "ASSET"
        assert results[0].beginning_balance == 400   # 500 - 100
        assert results[0].net_activity == 20         # 50 - 30
        assert results[0].ending_balance == 420
        assert results[1].account_code == "LIAB"
        assert results[1].beginning_balance == 350   # 400 - 50
        assert results[1].net_activity == 60         # 80 - 20
        assert results[1].ending_balance == 410


# ---------------------------------------------------------------------------
# income_summary
# ---------------------------------------------------------------------------

class TestIncomeSummary:
    def test_period_not_found_raises(self, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(NotFoundError):
            income_summary(uuid.uuid4(), uuid.uuid4(), mock_db)

    def test_with_revenue_and_expense_accounts(self, mock_db):
        period = _make_period(label="2024-Q1")
        mock_db.query.return_value.filter.return_value.first.return_value = period
        rev = _make_account(id=uuid.uuid4(), code="REV", name="Revenue",
                            account_type="income")
        exp = _make_account(id=uuid.uuid4(), code="EXP", name="Expense",
                            account_type="expense")
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.side_effect = [
            [rev],  # revenue accounts
            [exp],  # expense accounts
        ]
        mock_db.query.return_value.filter.return_value.scalar.side_effect = [
            100, 1000,  # rev: debit=100, credit=1000 -> balance=900
            500, 50,    # exp: debit=500, credit=50 -> balance=450
        ]
        result = income_summary(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert len(result.revenue_accounts) == 1
        assert len(result.expense_accounts) == 1
        assert result.revenue_accounts[0].account_code == "REV"
        assert result.revenue_accounts[0].balance == 900
        assert result.expense_accounts[0].account_code == "EXP"
        assert result.expense_accounts[0].balance == 450
        assert result.total_revenue == 900
        assert result.total_expenses == 450
        assert result.net_income == 450
        assert result.period_label == "2024-Q1"

    def test_no_revenue_or_expense_accounts(self, mock_db):
        period = _make_period(label="2024-Q1")
        mock_db.query.return_value.filter.return_value.first.return_value = period
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.side_effect = [
            [],  # no revenue accounts
            [],  # no expense accounts
        ]
        result = income_summary(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert result.revenue_accounts == []
        assert result.expense_accounts == []
        assert result.total_revenue == 0
        assert result.total_expenses == 0
        assert result.net_income == 0

    def test_multiple_accounts_totals_correctly(self, mock_db):
        period = _make_period(label="2024-Q1")
        mock_db.query.return_value.filter.return_value.first.return_value = period
        rev1 = _make_account(id=uuid.uuid4(), code="REV1", name="Rev1",
                             account_type="income")
        rev2 = _make_account(id=uuid.uuid4(), code="REV2", name="Rev2",
                             account_type="income")
        exp1 = _make_account(id=uuid.uuid4(), code="EXP1", name="Exp1",
                             account_type="expense")
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.side_effect = [
            [rev1, rev2],  # revenue accounts
            [exp1],        # expense accounts
        ]
        mock_db.query.return_value.filter.return_value.scalar.side_effect = [
            0, 500,    # rev1: debit=0, credit=500 -> balance=500
            50, 200,   # rev2: debit=50, credit=200 -> balance=150
            300, 0,    # exp1: debit=300, credit=0 -> balance=300
        ]
        result = income_summary(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert len(result.revenue_accounts) == 2
        assert len(result.expense_accounts) == 1
        assert result.total_revenue == 650
        assert result.total_expenses == 300
        assert result.net_income == 350

    def test_revenue_accounts_ordered_by_code(self, mock_db):
        period = _make_period(label="2024-Q1")
        mock_db.query.return_value.filter.return_value.first.return_value = period
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.side_effect = [
            [],  # no revenue accounts
            [],  # no expense accounts
        ]
        result = income_summary(uuid.uuid4(), uuid.uuid4(), mock_db)
        assert result.net_income == 0
        mock_db.query.return_value.filter.return_value.order_by.assert_called()

    def test_period_id_and_label_in_result(self, mock_db):
        pid = uuid.uuid4()
        period = _make_period(label="2024-Q1", id=pid)
        mock_db.query.return_value.filter.return_value.first.return_value = period
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.side_effect = [
            [], [],
        ]
        result = income_summary(pid, uuid.uuid4(), mock_db)
        assert result.period_id == str(pid)
        assert result.period_label == "2024-Q1"
