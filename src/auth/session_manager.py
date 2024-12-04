import uuid
import threading
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Session:
    id: str
    user_id: str
    tenant_id: str
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_activity: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    is_active: bool = True
    metadata: dict = field(default_factory=dict)


class SessionManager:
    def __init__(self):
        self._sessions: dict[str, Session] = {}
        self._user_sessions: dict[str, set[str]] = {}
        self._lock = threading.RLock()

    def create_session(self, user_id: str, tenant_id: str, ip_address: str | None = None, user_agent: str | None = None, metadata: dict | None = None) -> Session:
        session = Session(
            id=str(uuid.uuid4()),
            user_id=user_id,
            tenant_id=tenant_id,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata=metadata or {},
        )
        with self._lock:
            self._sessions[session.id] = session
            if user_id not in self._user_sessions:
                self._user_sessions[user_id] = set()
            self._user_sessions[user_id].add(session.id)
        return session

    def get_session(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def touch_session(self, session_id: str) -> bool:
        session = self._sessions.get(session_id)
        if session and session.is_active:
            session.last_activity = datetime.now(timezone.utc)
            return True
        return False

    def invalidate_session(self, session_id: str) -> bool:
        with self._lock:
            session = self._sessions.get(session_id)
            if session and session.is_active:
                session.is_active = False
                user_sessions = self._user_sessions.get(session.user_id, set())
                user_sessions.discard(session_id)
                return True
            return False

    def invalidate_user_sessions(self, user_id: str, exclude_session_id: str | None = None) -> int:
        with self._lock:
            session_ids = list(self._user_sessions.get(user_id, set()))
            count = 0
            for sid in session_ids:
                if exclude_session_id and sid == exclude_session_id:
                    continue
                if self.invalidate_session(sid):
                    count += 1
            return count

    def get_user_sessions(self, user_id: str) -> list[Session]:
        with self._lock:
            session_ids = self._user_sessions.get(user_id, set())
            return [self._sessions[sid] for sid in session_ids if sid in self._sessions]

    def cleanup_expired(self, max_age_days: int = 30) -> int:
        with self._lock:
            cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
            expired = [sid for sid, s in self._sessions.items() if s.created_at < cutoff]
            for sid in expired:
                self._sessions.pop(sid, None)
            return len(expired)

    def count_active(self) -> int:
        return len([s for s in self._sessions.values() if s.is_active])
