import pytest
from src.auth.permission_checker import has_permission, get_permissions_for_role
from src.auth.password_policy import validate_password_strength, score_password
from src.auth.session_manager import SessionManager


class TestPermissionChecker:
    def test_admin_has_transaction_create(self):
        assert has_permission("admin", "transactions:create") is True

    def test_viewer_cannot_create(self):
        assert has_permission("viewer", "transactions:create") is False

    def test_viewer_can_read(self):
        assert has_permission("viewer", "transactions:read") is True

    def test_admin_can_manage_users(self):
        assert has_permission("admin", "users:manage") is True

    def test_accountant_cannot_manage_users(self):
        assert has_permission("accountant", "users:manage") is False

    def test_super_admin_can_manage_tenants(self):
        assert has_permission("super_admin", "tenants:manage") is True

    def test_admin_cannot_manage_tenants(self):
        assert has_permission("admin", "tenants:manage") is False

    def test_role_inheritance(self):
        assert has_permission("super_admin", "transactions:void") is True

    def test_get_permissions_for_role(self):
        perms = get_permissions_for_role("viewer")
        assert "transactions:read" in perms
        assert "transactions:create" not in perms

    def test_unknown_permission(self):
        assert has_permission("admin", "nonexistent") is False


class TestPasswordPolicy:
    def test_valid_password(self):
        result = validate_password_strength("Abcd1234!")
        assert result.is_valid is True

    def test_too_short(self):
        result = validate_password_strength("Ab1!")
        assert result.is_valid is False
        assert any("8 characters" in e for e in result.errors)

    def test_no_uppercase(self):
        result = validate_password_strength("abcd1234!")
        assert result.is_valid is False

    def test_no_digit(self):
        result = validate_password_strength("Abcdefgh!")
        assert result.is_valid is False

    def test_no_special(self):
        result = validate_password_strength("Abcd1234")
        assert result.is_valid is False

    def test_score_weak(self):
        assert score_password("ab") == 0

    def test_score_strong(self):
        score = score_password("Abcd1234!")
        assert score >= 3


class TestSessionManager:
    def test_create_session(self):
        sm = SessionManager()
        session = sm.create_session("user-1", "tenant-1")
        assert session.id is not None
        assert session.is_active is True

    def test_get_session(self):
        sm = SessionManager()
        session = sm.create_session("user-1", "tenant-1")
        assert sm.get_session(session.id) is session

    def test_invalidate_session(self):
        sm = SessionManager()
        session = sm.create_session("user-1", "tenant-1")
        assert sm.invalidate_session(session.id) is True
        assert sm.get_session(session.id).is_active is False

    def test_invalidate_user_sessions(self):
        sm = SessionManager()
        sm.create_session("user-1", "tenant-1")
        sm.create_session("user-1", "tenant-1")
        assert sm.invalidate_user_sessions("user-1") == 2

    def test_get_user_sessions(self):
        sm = SessionManager()
        sm.create_session("user-1", "tenant-1")
        sessions = sm.get_user_sessions("user-1")
        assert len(sessions) == 1

    def test_count_active(self):
        sm = SessionManager()
        sm.create_session("u1", "t1")
        assert sm.count_active() == 1
