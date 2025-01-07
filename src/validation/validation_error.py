from dataclasses import dataclass, field


@dataclass
class ValidationIssue:
    field: str
    code: str
    message: str
    context: dict | None = None


class ValidationResult:
    def __init__(self):
        self._issues: list[ValidationIssue] = []

    def add_issue(self, field: str, code: str, message: str, context: dict | None = None) -> None:
        self._issues.append(ValidationIssue(field=field, code=code, message=message, context=context))

    def add_issues(self, issues: list[ValidationIssue]) -> None:
        self._issues.extend(issues)

    @property
    def has_errors(self) -> bool:
        return len(self._issues) > 0

    @property
    def issues(self) -> list[ValidationIssue]:
        return list(self._issues)

    def raise_if_invalid(self) -> None:
        if self.has_errors:
            raise ValidationException(self._issues)

    def __bool__(self) -> bool:
        return not self.has_errors


class ValidationException(Exception):
    def __init__(self, issues: list[ValidationIssue]):
        self.issues = issues
        messages = "; ".join(f"{i.field}: {i.message}" for i in issues)
        super().__init__(f"Validation failed: {messages}")

    def to_dict(self) -> dict:
        return {
            "error": "VALIDATION_ERROR",
            "message": "Validation failed",
            "issues": [
                {"field": i.field, "code": i.code, "message": i.message, "context": i.context}
                for i in self.issues
            ],
        }
