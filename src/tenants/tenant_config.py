from dataclasses import dataclass, field
from typing import Any


@dataclass
class TenantConfig:
    tenant_id: str
    settings: dict[str, Any] = field(default_factory=dict)
    feature_flags: dict[str, bool] = field(default_factory=dict)
    overrides: dict[str, Any] = field(default_factory=dict)


DEFAULT_FEATURE_FLAGS = {
    "reports_enabled": True,
    "budget_alerts": True,
    "multi_currency": False,
    "approval_workflow": True,
    "reconciliation": False,
    "audit_trail": True,
    "batch_notifications": False,
}


class TenantConfigStore:
    def __init__(self):
        self._configs: dict[str, TenantConfig] = {}

    def get_or_create(self, tenant_id: str) -> TenantConfig:
        if tenant_id not in self._configs:
            self._configs[tenant_id] = TenantConfig(
                tenant_id=tenant_id,
                feature_flags=dict(DEFAULT_FEATURE_FLAGS),
            )
        return self._configs[tenant_id]

    def set_config(self, tenant_id: str, key: str, value: Any) -> None:
        config = self.get_or_create(tenant_id)
        config.settings[key] = value

    def get_config(self, tenant_id: str, key: str, default: Any = None) -> Any:
        config = self.get_or_create(tenant_id)
        return config.overrides.get(key, config.settings.get(key, default))

    def set_feature_flag(self, tenant_id: str, flag: str, enabled: bool) -> None:
        config = self.get_or_create(tenant_id)
        config.feature_flags[flag] = enabled

    def is_feature_enabled(self, tenant_id: str, flag: str) -> bool:
        config = self.get_or_create(tenant_id)
        return config.feature_flags.get(flag, DEFAULT_FEATURE_FLAGS.get(flag, False))

    def set_override(self, tenant_id: str, key: str, value: Any) -> None:
        config = self.get_or_create(tenant_id)
        config.overrides[key] = value

    def clear(self) -> None:
        self._configs.clear()
