from sqlalchemy.orm import Session

from src.tenants.context import get_current_tenant_id


def validate_tenant_isolation(entity, tenant_id_field: str = "tenant_id") -> None:
    current_tenant = get_current_tenant_id()
    if current_tenant is None:
        return
    entity_tenant = getattr(entity, tenant_id_field, None)
    if entity_tenant is None:
        return
    import uuid
    try:
        current = uuid.UUID(current_tenant) if isinstance(current_tenant, str) else current_tenant
        entity_tid = uuid.UUID(str(entity_tenant)) if isinstance(entity_tenant, str) else entity_tenant
        if current != entity_tid:
            raise PermissionError(f"Tenant isolation violation: entity belongs to tenant {entity_tenant}, but current context is {current_tenant}")
    except (ValueError, AttributeError):
        pass


def assert_same_tenant(entity_a, entity_b, a_label: str = "entity_a", b_label: str = "entity_b") -> None:
    tid_a = getattr(entity_a, "tenant_id", None)
    tid_b = getattr(entity_b, "tenant_id", None)
    if tid_a and tid_b and str(tid_a) != str(tid_b):
        raise PermissionError(f"Cross-tenant reference: {a_label} (tenant {tid_a}) and {b_label} (tenant {tid_b})")
