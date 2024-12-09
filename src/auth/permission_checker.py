from functools import wraps
from typing import Callable


ROLE_HIERARCHY = {
    "super_admin": ["admin", "manager", "accountant", "viewer"],
    "admin": ["manager", "accountant", "viewer"],
    "manager": ["accountant", "viewer"],
    "accountant": ["viewer"],
    "viewer": [],
}


PERMISSION_MATRIX = {
    "transactions:create": {"super_admin", "admin", "manager", "accountant"},
    "transactions:read": {"super_admin", "admin", "manager", "accountant", "viewer"},
    "transactions:void": {"super_admin", "admin", "manager"},
    "transactions:approve": {"super_admin", "admin", "manager"},
    "accounts:create": {"super_admin", "admin", "manager"},
    "accounts:read": {"super_admin", "admin", "manager", "accountant", "viewer"},
    "accounts:close": {"super_admin", "admin", "manager"},
    "accounts:edit": {"super_admin", "admin", "manager"},
    "budgets:create": {"super_admin", "admin", "manager"},
    "budgets:read": {"super_admin", "admin", "manager", "accountant"},
    "budgets:modify": {"super_admin", "admin", "manager"},
    "users:manage": {"super_admin", "admin"},
    "users:read": {"super_admin", "admin", "manager"},
    "tenants:manage": {"super_admin"},
    "reports:generate": {"super_admin", "admin", "manager", "accountant"},
    "reports:export": {"super_admin", "admin", "manager", "accountant"},
    "audit:read": {"super_admin", "admin"},
    "approvals:manage": {"super_admin", "admin", "manager"},
    "settings:manage": {"super_admin", "admin"},
}


def has_permission(role: str, permission: str) -> bool:
    allowed_roles = PERMISSION_MATRIX.get(permission, set())
    if role in allowed_roles:
        return True
    inherited = ROLE_HIERARCHY.get(role, [])
    return any(r in allowed_roles for r in inherited)


def require_permission(permission: str):
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            user_role = kwargs.get("user_role") or _find_role_in_args(args, kwargs)
            if user_role is None:
                raise PermissionError(f"Permission denied: {permission}")
            if not has_permission(user_role, permission):
                raise PermissionError(f"Permission denied: {permission}")
            return func(*args, **kwargs)
        return wrapper
    return decorator


def _find_role_in_args(args, kwargs) -> str | None:
    for key in ("role", "user_role"):
        if key in kwargs:
            return kwargs[key]
    for arg in args:
        if isinstance(arg, str) and arg in ROLE_HIERARCHY:
            return arg
    return None


def get_permissions_for_role(role: str) -> list[str]:
    result = []
    for permission, allowed_roles in PERMISSION_MATRIX.items():
        if role in allowed_roles:
            result.append(permission)
        else:
            inherited = ROLE_HIERARCHY.get(role, [])
            if any(r in allowed_roles for r in inherited):
                result.append(permission)
    return sorted(result)
