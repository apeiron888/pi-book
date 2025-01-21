from typing import Any


class DiffEngine:
    def compute(self, before: dict | None, after: dict | None) -> dict:
        if before is None and after is None:
            return {}
        if before is None:
            return {k: {"from": None, "to": v} for k, v in (after or {}).items()}
        if after is None:
            return {k: {"from": v, "to": None} for k, v in before.items()}

        all_keys = set(before.keys()) | set(after.keys())
        diff = {}
        for key in all_keys:
            old_val = before.get(key)
            new_val = after.get(key)
            if old_val != new_val:
                diff[key] = {"from": self._serialize(old_val), "to": self._serialize(new_val)}
        return diff

    def _serialize(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {k: self._serialize(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self._serialize(v) for v in value]
        if hasattr(value, "isoformat"):
            return value.isoformat()
        return value

    def summarize(self, diff: dict) -> str:
        changes = []
        for field, change in diff.items():
            changes.append(f"{field}: {change['from']} -> {change['to']}")
        return "; ".join(changes) if changes else "no changes"


DIFF_ENGINE = DiffEngine()
