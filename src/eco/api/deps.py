"""Shared request dependencies: session resolution and authorization."""
from __future__ import annotations

from datetime import timedelta

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from eco.config import get_settings
from eco.db import get_db
from eco.models import SessionRow, User, as_utc, utcnow
from eco.security import sessions

COOKIE = "eco_session"
TOUCH_INTERVAL = timedelta(minutes=1)


def _raw_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.cookies.get(COOKIE)


def _resolve(request: Request, db: Session) -> tuple[User, SessionRow] | None:
    raw = _raw_token(request)
    if not raw:
        return None
    row = db.scalar(select(SessionRow).where(SessionRow.token_digest == sessions.digest(raw)))
    if row is None:
        return None
    times = sessions.SessionTimes(as_utc(row.created_at), as_utc(row.last_seen_at), row.revoked)
    if not sessions.is_valid(times):
        return None
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    if utcnow() - as_utc(row.last_seen_at) > TOUCH_INTERVAL:
        row.last_seen_at = utcnow()
        db.commit()
    return user, row


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    found = _resolve(request, db)
    return found[0] if found else None


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    found = _resolve(request, db)
    if not found:
        raise HTTPException(401, "Sign in to continue.")
    return found[0]


def current_session(request: Request, db: Session = Depends(get_db)) -> SessionRow:
    found = _resolve(request, db)
    if not found:
        raise HTTPException(401, "Sign in to continue.")
    return found[1]


def require_admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Administrator access required.")
    return user


def start_session(db: Session, user: User, request: Request) -> str:
    raw, digest = sessions.new_token()
    db.add(SessionRow(user_id=user.id, token_digest=digest,
                      user_agent=(request.headers.get("user-agent") or "")[:255]))
    db.commit()
    return raw


def set_session_cookie(response: Response, raw: str) -> None:
    response.set_cookie(COOKIE, raw, max_age=int(sessions.ABSOLUTE_TIMEOUT.total_seconds()),
                        httponly=True, samesite="strict", secure=get_settings().secure_cookies, path="/")


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")
