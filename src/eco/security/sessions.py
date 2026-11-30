"""Session tokens. The raw token goes to the client once; only its SHA-256
digest is stored, so a database leak does not leak usable sessions."""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

IDLE_TIMEOUT = timedelta(days=7)
ABSOLUTE_TIMEOUT = timedelta(days=30)


def new_token() -> tuple[str, str]:
    """Return (raw_token, stored_digest)."""
    raw = secrets.token_urlsafe(32)
    return raw, digest(raw)


def digest(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


@dataclass(frozen=True)
class SessionTimes:
    created_at: datetime
    last_seen_at: datetime
    revoked: bool = False


def is_valid(s: SessionTimes, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    if s.revoked:
        return False
    return now - s.last_seen_at <= IDLE_TIMEOUT and now - s.created_at <= ABSOLUTE_TIMEOUT
