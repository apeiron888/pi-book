from enum import Enum


class ErrorCode(str, Enum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    FORBIDDEN = "FORBIDDEN"
    UNAUTHORIZED = "UNAUTHORIZED"
    INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"
    ACCOUNT_CLOSED = "ACCOUNT_CLOSED"
    PERIOD_CLOSED = "PERIOD_CLOSED"
    INVALID_STATUS_TRANSITION = "INVALID_STATUS_TRANSITION"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    TEMPLATE_ERROR = "TEMPLATE_ERROR"
    DELIVERY_FAILED = "DELIVERY_FAILED"
    IMPORT_ERROR = "IMPORT_ERROR"
    RECONCILIATION_ERROR = "RECONCILIATION_ERROR"
    CURRENCY_MISMATCH = "CURRENCY_MISMATCH"
    TENANT_MISMATCH = "TENANT_MISMATCH"
    JOB_FAILED = "JOB_FAILED"
    CACHE_ERROR = "CACHE_ERROR"
    RATE_LIMIT = "RATE_LIMIT"
    DEPENDENCY_FAILED = "DEPENDENCY_FAILED"


class AppError(Exception):
    def __init__(self, message: str, error_code: ErrorCode, context: dict | None = None):
        self.message = message
        self.error_code = error_code
        self.context = context or {}
        super().__init__(self.message)

    def to_dict(self) -> dict:
        return {
            "error": self.error_code.value,
            "message": self.message,
            "context": self.context,
        }


class NotFoundError(AppError):
    def __init__(self, resource_type: str, resource_id: str, message: str | None = None):
        super().__init__(
            message or f"{resource_type} not found: {resource_id}",
            ErrorCode.NOT_FOUND,
            {"resource_type": resource_type, "resource_id": resource_id},
        )


class ConflictError(AppError):
    def __init__(self, resource_type: str, reason: str, detail: dict | None = None):
        super().__init__(
            f"{resource_type} conflict: {reason}",
            ErrorCode.CONFLICT,
            {"resource_type": resource_type, "reason": reason, **(detail or {})},
        )


class ForbiddenError(AppError):
    def __init__(self, resource: str, action: str, reason: str | None = None):
        super().__init__(
            reason or f"Not authorized to {action} {resource}",
            ErrorCode.FORBIDDEN,
            {"resource": resource, "action": action},
        )


class UnauthorizedError(AppError):
    def __init__(self, reason: str = "Authentication required"):
        super().__init__(reason, ErrorCode.UNAUTHORIZED)


class ValidationError_(AppError):
    def __init__(self, field: str, code: str, message: str, context: dict | None = None):
        super().__init__(
            message,
            ErrorCode.VALIDATION_ERROR,
            {"field": field, "code": code, **(context or {})},
        )
