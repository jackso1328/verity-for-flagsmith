"""In-memory server-side session store for Live Flagsmith connections.

Security properties & documented limitations:
- Credentials (`admin_api_key` and `environment_key`s) are held in `SecretStr` objects strictly in
  process memory and are never written to disk, logs, or HTTP responses.
- Clients identify their session only via an opaque random `HttpOnly`, `SameSite=Lax` cookie.
- Limitation: Single-process in-memory store (capped at 32 sessions, 2-hour idle TTL). Restarting
  the Verity server clears active interactive sessions. Designed for local/team developer usage,
  not as a multi-tenant public credential vault.
"""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Literal

from pydantic import SecretStr

from verity.integrations.flagsmith.models import (
    ExperimentSummary,
    OrganisationInfo,
    ProjectInfo,
    RedactedEnvironmentInfo,
    WarehouseConnectionInfo,
)
from verity.models import CheckResult, VerificationStatus

SESSION_COOKIE_NAME = "verity_live_session"
MAX_ACTIVE_SESSIONS = 32
SESSION_TTL_SECONDS = 7200.0


@dataclass
class LiveSessionData:
    session_id: str
    api_url: str
    admin_api_key: SecretStr
    auth_scheme: Literal["Api-Key", "Token"]
    timeout_seconds: float = 10.0

    # Internal secret map: environment.id -> SecretStr(api_key)
    env_keys_by_id: dict[int, SecretStr] = field(default_factory=dict)
    selected_environment_key: SecretStr | None = None
    selected_environment_name: str | None = None
    selected_project_id: int | None = None
    selected_environment_id: int | None = None
    selected_experiment_id: int | None = None

    # Cached non-sensitive discovery snapshot
    connection_status: VerificationStatus = VerificationStatus.UNKNOWN
    connection_checks: list[CheckResult] = field(default_factory=list)
    organisations: list[OrganisationInfo] = field(default_factory=list)
    projects: list[ProjectInfo] = field(default_factory=list)
    environments: list[RedactedEnvironmentInfo] = field(default_factory=list)
    warehouses: list[WarehouseConnectionInfo] = field(default_factory=list)
    experiments: list[ExperimentSummary] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)

    last_accessed_monotonic: float = field(default_factory=time.monotonic)


class LiveSessionStore:
    """Bounded, thread-safe in-memory store for interactive Live Flagsmith sessions."""

    def __init__(
        self,
        *,
        max_sessions: int = MAX_ACTIVE_SESSIONS,
        ttl_seconds: float = SESSION_TTL_SECONDS,
    ) -> None:
        self._max_sessions = max_sessions
        self._ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._sessions: dict[str, LiveSessionData] = {}

    def _prune_expired_unlocked(self, now: float) -> None:
        expired = [
            sid
            for sid, data in self._sessions.items()
            if (now - data.last_accessed_monotonic) > self._ttl_seconds
        ]
        for sid in expired:
            self._sessions.pop(sid, None)

    def create_or_replace(
        self,
        existing_session_id: str | None,
        data: LiveSessionData,
    ) -> str:
        now = time.monotonic()
        with self._lock:
            self._prune_expired_unlocked(now)
            if existing_session_id and existing_session_id in self._sessions:
                self._sessions.pop(existing_session_id, None)
            while len(self._sessions) >= self._max_sessions:
                oldest_id = min(
                    self._sessions,
                    key=lambda k: self._sessions[k].last_accessed_monotonic,
                )
                self._sessions.pop(oldest_id, None)
            sid = secrets.token_urlsafe(32)
            data.session_id = sid
            data.last_accessed_monotonic = now
            self._sessions[sid] = data
            return sid

    def get(self, session_id: str | None) -> LiveSessionData | None:
        if not session_id:
            return None
        now = time.monotonic()
        with self._lock:
            self._prune_expired_unlocked(now)
            session = self._sessions.get(session_id)
            if session is not None:
                session.last_accessed_monotonic = now
            return session

    def delete(self, session_id: str | None) -> None:
        if not session_id:
            return
        with self._lock:
            self._sessions.pop(session_id, None)
