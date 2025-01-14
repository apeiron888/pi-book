import pytest
from decimal import Decimal
from datetime import date, datetime, timezone

from src.validation.validation_error import ValidationIssue, ValidationResult, ValidationException
from src.validation.validator_chain import ValidatorChain
from src.validation.field_validators import (
    validate_required, validate_string_length, validate_numeric_range,
    validate_date_range, validate_date_not_in_past,
)
from src.validation.cross_field import validate_debits_equal_credits, validate_at_least_one_debit_and_credit
from src.validation.domain_validators import validate_account_code, validate_currency_code, validate_account_type


class TestValidationResult:
    def test_empty_result_is_valid(self):
        r = ValidationResult()
        assert r.has_errors is False
        assert bool(r) is True

    def test_add_issue_makes_invalid(self):
        r = ValidationResult()
        r.add_issue("name", "REQUIRED", "Name is required")
        assert r.has_errors is True
        assert bool(r) is False

    def test_raise_if_invalid_raises(self):
        r = ValidationResult()
        r.add_issue("name", "REQUIRED", "Name is required")
        with pytest.raises(ValidationException) as exc:
            r.raise_if_invalid()
        assert len(exc.value.issues) == 1


class TestFieldValidators:
    def test_required_none(self):
        issues = []
        validate_required(None, "name", issues)
        assert len(issues) == 1

    def test_required_empty_string(self):
        issues = []
        validate_required("", "name", issues)
        assert len(issues) == 1

    def test_required_valid(self):
        issues = []
        validate_required("hello", "name", issues)
        assert len(issues) == 0

    def test_string_length_too_short(self):
        issues = validate_string_length("ab", "code", min_len=3, issues_list=[])
        assert any(i["code"] == "TOO_SHORT" for i in issues)

    def test_string_length_too_long(self):
        issues = validate_string_length("x" * 20, "code", max_len=10, issues_list=[])
        assert any(i["code"] == "TOO_LONG" for i in issues)

    def test_numeric_range(self):
        issues = validate_numeric_range(Decimal("-5"), "amount", min_val=Decimal("0"), issues_list=[])
        assert any(i["code"] == "TOO_LOW" for i in issues)

    def test_date_range_invalid(self):
        issues = validate_date_range(
            date(2025, 12, 31), date(2025, 1, 1),
            "start", "end",
            issues_list=[],
        )
        assert any(i["code"] == "DATE_RANGE_INVALID" for i in issues)


class TestCrossFieldValidators:
    def test_debits_equal_credits(self):
        lines = [
            {"entry_type": "debit", "amount": 100},
            {"entry_type": "credit", "amount": 100},
        ]
        issues = validate_debits_equal_credits(lines, [])
        assert len(issues) == 0

    def test_debits_not_equal_credits(self):
        lines = [
            {"entry_type": "debit", "amount": 100},
            {"entry_type": "credit", "amount": 50},
        ]
        issues = validate_debits_equal_credits(lines, [])
        assert len(issues) == 1

    def test_at_least_one_debit_and_credit(self):
        issues = validate_at_least_one_debit_and_credit(
            [{"entry_type": "debit"}, {"entry_type": "credit"}], []
        )
        assert len(issues) == 0

    def test_missing_debit(self):
        issues = validate_at_least_one_debit_and_credit([{"entry_type": "credit"}], [])
        assert len(issues) == 1


class TestDomainValidators:
    def test_valid_account_code(self):
        issues = validate_account_code("123-45678", [])
        assert len(issues) == 0

    def test_invalid_account_code(self):
        issues = validate_account_code("abc", [])
        assert len(issues) == 1

    def test_valid_currency(self):
        issues = validate_currency_code("USD", [])
        assert len(issues) == 0

    def test_invalid_currency(self):
        issues = validate_currency_code("XYZ", [])
        assert len(issues) == 1

    def test_valid_account_type(self):
        issues = validate_account_type("asset", [])
        assert len(issues) == 0

    def test_invalid_account_type(self):
        issues = validate_account_type("invalid_type", [])
        assert len(issues) == 1


class TestValidatorChain:
    def test_chain_runs_all_validators(self):
        chain = ValidatorChain()
        chain.add(lambda d: [{"field": "a", "code": "ERR1", "message": "err1"}])
        chain.add(lambda d: [{"field": "b", "code": "ERR2", "message": "err2"}])
        result = chain.run({})
        assert result.has_errors is True
        assert len(result.issues) == 2

    def test_chain_validate_or_raise(self):
        chain = ValidatorChain()
        chain.add(lambda d: [{"field": "x", "code": "REQ", "message": "required"}])
        with pytest.raises(ValidationException):
            chain.validate_or_raise({})
