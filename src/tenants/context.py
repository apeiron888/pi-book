import contextvars
import uuid

current_tenant_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("current_tenant_id", default=None)
current_user_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("current_user_id", default=None)
current_user_role: contextvars.ContextVar[str | None] = contextvars.ContextVar("current_user_role", default=None)


def get_current_tenant_id() -> str | None:
    return current_tenant_id.get()


def set_current_tenant_id(tenant_id: str | None) -> None:
    current_tenant_id.set(tenant_id)


def get_current_user_id() -> str | None:
    return current_user_id.get()


def set_current_user_id(user_id: str | None) -> None:
    current_user_id.set(user_id)


def get_current_user_role() -> str | None:
    return current_user_role.get()


def set_current_user_role(role: str | None) -> None:
    current_user_role.set(role)


class TenantContext:
    def __init__(self, tenant_id: str, user_id: str | None = None, role: str | None = None):
        self.tenant_id = tenant_id
        self.user_id = user_id
        self.role = role
        self._token_tid = None
        self._token_uid = None
        self._token_role = None

    def __enter__(self):
        self._token_tid = current_tenant_id.set(self.tenant_id)
        self._token_uid = current_user_id.set(self.user_id)
        self._token_role = current_user_role.set(self.role)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._token_tid:
            current_tenant_id.reset(self._token_tid)
        if self._token_uid:
            current_user_id.reset(self._token_uid)
        if self._token_role:
            current_user_role.reset(self._token_role)
