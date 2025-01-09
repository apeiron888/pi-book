from typing import Callable
from src.validation.validation_error import ValidationResult, ValidationException


ValidatorFn = Callable[[dict], list]


class ValidatorChain:
    def __init__(self):
        self._validators: list[ValidatorFn] = []

    def add(self, validator: ValidatorFn) -> "ValidatorChain":
        self._validators.append(validator)
        return self

    def extend(self, validators: list[ValidatorFn]) -> "ValidatorChain":
        self._validators.extend(validators)
        return self

    def run(self, data: dict) -> ValidationResult:
        result = ValidationResult()
        for validator in self._validators:
            issues = validator(data) or []
            for issue in issues:
                result.add_issue(
                    field=issue["field"],
                    code=issue["code"],
                    message=issue["message"],
                    context=issue.get("context"),
                )
        return result

    def validate_or_raise(self, data: dict) -> None:
        result = self.run(data)
        if result.has_errors:
            raise ValidationException(result.issues)

    def __call__(self, data: dict) -> ValidationResult:
        return self.run(data)
