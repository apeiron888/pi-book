import pytest
import uuid
from src.tenants.context import TenantContext, get_current_tenant_id, get_current_user_id, get_current_user_role
from src.tenants.tenant_config import TenantConfigStore
from src.tenants.scoped_repository import ScopedRepository
from src.tenants.isolation_guard import validate_tenant_isolation, assert_same_tenant


class TestTenantContext:
    def test_context_var_defaults(self):
        assert get_current_tenant_id() is None
        assert get_current_user_id() is None

    def test_context_var_set_and_get(self):
        with TenantContext(tenant_id="tenant-1", user_id="user-1", role="admin"):
            assert get_current_tenant_id() == "tenant-1"
            assert get_current_user_id() == "user-1"
            assert get_current_user_role() == "admin"

    def test_context_var_restored_after_exit(self):
        with TenantContext(tenant_id="tenant-1"):
            pass
        assert get_current_tenant_id() is None

    def test_nested_context(self):
        with TenantContext(tenant_id="outer"):
            with TenantContext(tenant_id="inner"):
                assert get_current_tenant_id() == "inner"
            assert get_current_tenant_id() == "outer"


class TestTenantConfig:
    def test_get_or_create(self):
        store = TenantConfigStore()
        config = store.get_or_create("tenant-1")
        assert config.tenant_id == "tenant-1"

    def test_set_and_get_config(self):
        store = TenantConfigStore()
        store.set_config("tenant-1", "max_invoice_amount", 10000)
        assert store.get_config("tenant-1", "max_invoice_amount") == 10000

    def test_get_config_default(self):
        store = TenantConfigStore()
        assert store.get_config("tenant-1", "nonexistent", "default") == "default"

    def test_feature_flag_default(self):
        store = TenantConfigStore()
        assert store.is_feature_enabled("tenant-1", "reports_enabled") is True
        assert store.is_feature_enabled("tenant-1", "multi_currency") is False

    def test_set_feature_flag(self):
        store = TenantConfigStore()
        store.set_feature_flag("tenant-1", "multi_currency", True)
        assert store.is_feature_enabled("tenant-1", "multi_currency") is True

    def test_set_override(self):
        store = TenantConfigStore()
        store.set_config("tenant-1", "key", "original")
        store.set_override("tenant-1", "key", "overridden")
        assert store.get_config("tenant-1", "key") == "overridden"


class TestIsolationGuard:
    def test_validate_tenant_isolation_same(self):
        class FakeEntity:
            tenant_id = uuid.uuid4()

        with TenantContext(tenant_id=str(FakeEntity.tenant_id)):
            validate_tenant_isolation(FakeEntity())

    def test_assert_same_tenant(self):
        tid = uuid.uuid4()
        class EntityA:
            tenant_id = tid
        class EntityB:
            tenant_id = tid
        assert_same_tenant(EntityA(), EntityB())

    def test_assert_same_tenant_raises(self):
        class EntityA:
            tenant_id = uuid.uuid4()
        class EntityB:
            tenant_id = uuid.uuid4()
        with pytest.raises(PermissionError):
            assert_same_tenant(EntityA(), EntityB())
