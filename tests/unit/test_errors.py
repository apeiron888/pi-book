import pytest
from src.errors.base import (
    AppError, ErrorCode, NotFoundError, ConflictError, ForbiddenError, UnauthorizedError,
)
from src.errors.http_mapping import error_to_http_status
from src.errors.serializer import serialize_error, serialize_unexpected


class TestErrorHierarchy:
    def test_app_error_has_message_and_code(self):
        err = AppError("test error", ErrorCode.VALIDATION_ERROR)
        assert str(err) == "test error"
        assert err.error_code == ErrorCode.VALIDATION_ERROR

    def test_app_error_to_dict(self):
        err = AppError("test", ErrorCode.CONFLICT, {"key": "val"})
        d = err.to_dict()
        assert d["error"] == "CONFLICT"
        assert d["message"] == "test"
        assert d["context"]["key"] == "val"

    def test_not_found_error(self):
        err = NotFoundError("Account", "abc-123")
        assert err.error_code == ErrorCode.NOT_FOUND
        assert "Account" in err.message
        assert "abc-123" in err.message
        assert err.context["resource_type"] == "Account"

    def test_conflict_error(self):
        err = ConflictError("User", "email exists")
        assert err.error_code == ErrorCode.CONFLICT
        assert err.context["reason"] == "email exists"

    def test_forbidden_error(self):
        err = ForbiddenError("transactions", "void", "Not authorized")
        assert err.error_code == ErrorCode.FORBIDDEN
        assert err.context["resource"] == "transactions"

    def test_unauthorized_error(self):
        err = UnauthorizedError("Bad password")
        assert err.error_code == ErrorCode.UNAUTHORIZED
        assert "Bad password" in err.message


class TestHTTPMapping:
    def test_not_found_maps_to_404(self):
        err = NotFoundError("X", "1")
        assert error_to_http_status(err) == 404

    def test_conflict_maps_to_409(self):
        err = ConflictError("X", "dup")
        assert error_to_http_status(err) == 409

    def test_forbidden_maps_to_403(self):
        err = ForbiddenError("x", "y")
        assert error_to_http_status(err) == 403

    def test_unauthorized_maps_to_401(self):
        err = UnauthorizedError()
        assert error_to_http_status(err) == 401

    def test_unknown_error_maps_to_500(self):
        err = AppError("test", ErrorCode.CACHE_ERROR)
        assert error_to_http_status(err) == 500


class TestSerializer:
    def test_serialize_includes_request_id(self):
        err = NotFoundError("X", "1")
        result = serialize_error(err, request_id="req-123")
        assert result["request_id"] == "req-123"
        assert result["error"] == "NOT_FOUND"

    def test_serialize_unexpected(self):
        result = serialize_unexpected(ValueError("bad"), "req-456")
        assert result["request_id"] == "req-456"
        assert result["error"] == "INTERNAL_ERROR"
