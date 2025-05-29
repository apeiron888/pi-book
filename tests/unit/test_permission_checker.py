import pytest
from unittest.mock import Mock, MagicMock, patch

from src.auth.permission_checker import (
    has_permission,
    require_permission,
    _find_role_in_args,
    get_permissions_for_role,
    ROLE_HIERARCHY,
    PERMISSION_MATRIX,
)


class TestHasPermission:
    def test_direct_role_match(self):
        assert has_permission("admin", "transactions:create") is True

    def test_direct_role_denied(self):
        assert has_permission("viewer", "transactions:create") is False

    def test_viewer_can_read(self):
        assert has_permission("viewer", "transactions:read") is True

    def test_unknown_permission(self):
        assert has_permission("admin", "nonexistent") is False

    def test_super_admin_inherits_admin_permissions(self):
        assert has_permission("super_admin", "transactions:void") is True

    def test_admin_inherits_manager_permissions(self):
        assert has_permission("admin", "approvals:manage") is True

    def test_manager_inherits_accountant_permissions(self):
        assert has_permission("manager", "budgets:read") is True

    def test_accountant_inherits_viewer_permissions(self):
        assert has_permission("accountant", "transactions:read") is True

    def test_super_admin_tenant_manage(self):
        assert has_permission("super_admin", "tenants:manage") is True

    def test_admin_cannot_manage_tenants(self):
        assert has_permission("admin", "tenants:manage") is False

    def test_unknown_role(self):
        assert has_permission("hacker", "transactions:read") is False

    def test_role_hierarchy_chain(self):
        assert has_permission("super_admin", "budgets:read") is True


class TestGetPermissionsForRole:
    def test_viewer_permissions(self):
        perms = get_permissions_for_role("viewer")
        assert "transactions:read" in perms
        assert "transactions:create" not in perms
        assert "accounts:read" in perms

    def test_super_admin_permissions(self):
        perms = get_permissions_for_role("super_admin")
        assert "tenants:manage" in perms
        assert "users:manage" in perms
        assert "transactions:create" in perms
        assert "transactions:read" in perms

    def test_accountant_permissions_via_inheritance(self):
        perms = get_permissions_for_role("accountant")
        assert "transactions:create" in perms
        assert "transactions:read" in perms
        assert "reports:generate" in perms

    def test_manager_permissions(self):
        perms = get_permissions_for_role("manager")
        assert "transactions:approve" in perms
        assert "accounts:close" in perms

    def test_unknown_role_returns_empty(self):
        perms = get_permissions_for_role("unknown_role")
        assert perms == []

    def test_result_is_sorted(self):
        perms = get_permissions_for_role("admin")
        assert perms == sorted(perms)

    def test_permissions_via_inheritance_path(self):
        with patch.dict("src.auth.permission_checker.PERMISSION_MATRIX",
                        {"custom:inherited_only": {"viewer"}}, clear=False):
            perms = get_permissions_for_role("accountant")
            assert "custom:inherited_only" in perms


class TestRequirePermissionDecorator:
    def test_sufficient_permission_with_kwargs_user_role(self):
        @require_permission("transactions:create")
        def create_transaction(data, user_role=None):
            return "created"

        result = create_transaction({"amount": 100}, user_role="admin")
        assert result == "created"

    def test_insufficient_permission_raises(self):
        @require_permission("transactions:create")
        def create_transaction(data, user_role=None):
            return "created"

        with pytest.raises(PermissionError, match="Permission denied: transactions:create"):
            create_transaction({"amount": 100}, user_role="viewer")

    def test_no_user_role_raises(self):
        @require_permission("transactions:read")
        def read_transaction(data, user_role=None):
            return "read"

        with pytest.raises(PermissionError, match="Permission denied: transactions:read"):
            read_transaction({"id": 1})

    def test_with_role_in_kwargs(self):
        @require_permission("transactions:create")
        def create(data, role=None):
            return "ok"

        result = create({"amt": 1}, role="admin")
        assert result == "ok"

    def test_with_role_as_string_arg(self):
        @require_permission("transactions:read")
        def read(role, data):
            return "ok"

        result = read("admin", {"id": 1})
        assert result == "ok"

    def test_super_admin_bypass(self):
        @require_permission("tenants:manage")
        def manage(data, user_role=None):
            return "managed"

        result = manage({}, user_role="super_admin")
        assert result == "managed"

    def test_empty_args_and_kwargs_raises(self):
        @require_permission("transactions:read")
        def noop():
            return "ok"

        with pytest.raises(PermissionError, match="Permission denied: transactions:read"):
            noop()


class TestFindRoleInArgs:
    def test_finds_role_in_kwargs(self):
        result = _find_role_in_args((), {"role": "admin"})
        assert result == "admin"

    def test_finds_user_role_in_kwargs(self):
        result = _find_role_in_args((), {"user_role": "manager"})
        assert result == "manager"

    def test_finds_role_in_positional_args(self):
        result = _find_role_in_args(("admin", 42), {})
        assert result == "admin"

    def test_no_role_found(self):
        result = _find_role_in_args((1, 2, 3), {})
        assert result is None

    def test_kwargs_priority_over_args(self):
        result = _find_role_in_args(("viewer",), {"role": "admin"})
        assert result == "admin"

    def test_non_string_arg_is_skipped(self):
        result = _find_role_in_args((42, "admin"), {})
        assert result == "admin"

    def test_invalid_role_string_in_args_skipped(self):
        result = _find_role_in_args(("not_a_role",), {})
        assert result is None


class TestRoleHierarchy:
    def test_super_admin_inherits_all(self):
        for role in ["admin", "manager", "accountant", "viewer"]:
            assert role in ROLE_HIERARCHY["super_admin"]

    def test_viewer_inherits_none(self):
        assert ROLE_HIERARCHY["viewer"] == []

    def test_admin_inherits_correctly(self):
        assert ROLE_HIERARCHY["admin"] == ["manager", "accountant", "viewer"]

    def test_hierarchy_complete(self):
        expected_roles = {"super_admin", "admin", "manager", "accountant", "viewer"}
        assert set(ROLE_HIERARCHY.keys()) == expected_roles
