import pytest
from unittest.mock import Mock, MagicMock

from src.validation.validation_error import ValidationResult, ValidationException
from src.validation.validator_chain import ValidatorChain
from src.validation.decorators import validate_input


class TestValidateInputDecorator:
    def test_passing_validation_with_args(self):
        validator = Mock(spec=ValidatorChain)
        validator.validate_or_raise.return_value = None

        called_with = []

        @validate_input(validator)
        def create_entry(data, user=None):
            called_with.append(("create_entry", data, user))
            return "created"

        result = create_entry({"name": "test"}, user="admin")
        assert result == "created"
        validator.validate_or_raise.assert_called_once_with({"name": "test"})
        assert called_with == [("create_entry", {"name": "test"}, "admin")]

    def test_passing_validation_with_kwargs_data(self):
        validator = Mock(spec=ValidatorChain)
        validator.validate_or_raise.return_value = None

        called_with = []

        @validate_input(validator)
        def update_entry(data, user=None):
            called_with.append(("update_entry", data, user))
            return "updated"

        result = update_entry(data={"name": "updated"}, user="admin")
        assert result == "updated"
        validator.validate_or_raise.assert_called_once_with({"name": "updated"})

    def test_failing_validation_raises(self):
        validator = Mock(spec=ValidatorChain)
        validator.validate_or_raise.side_effect = ValidationException([])

        @validate_input(validator)
        def create_entry(data):
            return "created"

        with pytest.raises(ValidationException):
            create_entry({"bad": "data"})

    def test_none_data_skips_validation(self):
        validator = Mock(spec=ValidatorChain)

        @validate_input(validator)
        def noop(data=None):
            return "ok"

        result = noop(data=None)
        assert result == "ok"
        validator.validate_or_raise.assert_not_called()

    def test_empty_args_no_kwargs_data_skips_validation(self):
        validator = Mock(spec=ValidatorChain)

        @validate_input(validator)
        def noop():
            return "ok"

        result = noop()
        assert result == "ok"
        validator.validate_or_raise.assert_not_called()

    def test_validation_error_from_validator_propagates(self):
        validator = Mock(spec=ValidatorChain)
        validator.validate_or_raise.side_effect = ValueError("validator crashed")

        @validate_input(validator)
        def create_entry(data):
            return "created"

        with pytest.raises(ValueError, match="validator crashed"):
            create_entry({"data": "value"})

    def test_validator_chain_with_multiple_validators(self):
        validator = Mock(spec=ValidatorChain)
        validator.validate_or_raise.return_value = None

        @validate_input(validator)
        def process(data, extra=None):
            return "processed"

        result = process({"a": 1}, extra=True)
        assert result == "processed"
        validator.validate_or_raise.assert_called_once_with({"a": 1})

    def test_args_priority_over_kwargs_data(self):
        validator = Mock(spec=ValidatorChain)
        validator.validate_or_raise.return_value = None

        @validate_input(validator)
        def func(data, extra=None):
            return "ok"

        result = func("positional_data", extra=True)
        assert result == "ok"
        validator.validate_or_raise.assert_called_once_with("positional_data")
