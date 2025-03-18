from dataclasses import dataclass, field


DEFAULT_PREFERENCES = {
    "budget_alerts": True,
    "transaction_notifications": True,
    "account_notifications": True,
    "report_notifications": True,
    "approval_notifications": True,
    "system_notifications": True,
    "digest_frequency": "never",
}


@dataclass
class NotificationPreferences:
    user_id: str
    preferences: dict = field(default_factory=lambda: dict(DEFAULT_PREFERENCES))
    channels: dict = field(default_factory=lambda: {"in_app": True, "email": True})


class PreferenceManager:
    def __init__(self):
        self._prefs: dict[str, NotificationPreferences] = {}

    def get_or_create(self, user_id: str) -> NotificationPreferences:
        if user_id not in self._prefs:
            self._prefs[user_id] = NotificationPreferences(user_id=user_id)
        return self._prefs[user_id]

    def is_enabled(self, user_id: str, notification_type: str) -> bool:
        prefs = self.get_or_create(user_id)
        return prefs.preferences.get(notification_type, DEFAULT_PREFERENCES.get(notification_type, False))

    def set_preference(self, user_id: str, key: str, value: bool | str) -> None:
        prefs = self.get_or_create(user_id)
        if key in DEFAULT_PREFERENCES or key in prefs.preferences:
            prefs.preferences[key] = value

    def set_channel(self, user_id: str, channel: str, enabled: bool) -> None:
        prefs = self.get_or_create(user_id)
        prefs.channels[channel] = enabled

    def is_channel_enabled(self, user_id: str, channel: str) -> bool:
        prefs = self.get_or_create(user_id)
        return prefs.channels.get(channel, True)

    def bulk_set(self, user_id: str, preferences: dict) -> None:
        prefs = self.get_or_create(user_id)
        for key, value in preferences.items():
            if key in ("in_app", "email"):
                prefs.channels[key] = value
            else:
                prefs.preferences[key] = value
