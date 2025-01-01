from src.errors.base import AppError


def serialize_error(error: AppError, request_id: str | None = None) -> dict:
    result = error.to_dict()
    if request_id:
        result["request_id"] = request_id
    return result


def serialize_unexpected(error: Exception, request_id: str | None = None) -> dict:
    result = {
        "error": "INTERNAL_ERROR",
        "message": "An unexpected error occurred",
        "context": {"error_type": type(error).__name__},
    }
    if request_id:
        result["request_id"] = request_id
    return result
