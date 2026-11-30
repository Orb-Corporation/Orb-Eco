"""Eco ID: registration, sign-in, profile, password management and recovery."""
from __future__ import annotations

import logging

from datetime import timedelta
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from eco.api import schemas as s
from eco.api.deps import (clear_session_cookie, current_session, current_user, set_session_cookie,
                          start_session)
from eco.config import get_settings
from eco.db import get_db
from eco.models import EmailVerificationToken, RecoveryToken, SessionRow, User, as_utc, utcnow
from eco.security import sessions
from eco.security.passwords import (WeakPasswordError, hash_password, needs_rehash, verify_password)
from eco.security.ratelimit import FailureLimiter
from eco.services.mail import get_mailer

log = logging.getLogger("eco.auth")
router = APIRouter(prefix="/api", tags=["eco-id"])
limiter = FailureLimiter(max_failures=5, window_seconds=900)
login_ip_limiter = FailureLimiter(max_failures=30, window_seconds=900)
registration_limiter = FailureLimiter(max_failures=10, window_seconds=3600)
recovery_limiter = FailureLimiter(max_failures=5, window_seconds=900)
confirmation_limiter = FailureLimiter(max_failures=10, window_seconds=900)
email_verification_limiter = FailureLimiter(max_failures=3, window_seconds=3600)
email_verification_confirm_limiter = FailureLimiter(max_failures=10, window_seconds=3600)


def _client_key(request: Request, purpose: str, identity: str = "") -> str:
    host = request.client.host if request.client else "unknown"
    return f"{purpose}|{host}|{identity}"
RECOVERY_TTL = timedelta(minutes=30)
EMAIL_VERIFICATION_TTL = timedelta(hours=24)


@lru_cache
def _dummy_hash() -> str:
    return hash_password("timing-equaliser-password")


def user_out(u: User) -> s.UserOut:
    return s.UserOut(id=u.id, username=u.username, email=u.email, email_verified=u.email_verified,
                     pending_email=u.pending_email, display_name=u.display_name,
                     is_admin=u.is_admin, created_at=u.created_at)


def auth_out(request: Request, user: User, raw_token: str) -> s.AuthOut:
    # The web UI authenticates only through an HttpOnly cookie; do not expose
    # an additional bearer credential to browser JavaScript.
    browser_client = request.headers.get("x-eco-client", "").strip().lower() == "web"
    return s.AuthOut(token=None if browser_client else raw_token, user=user_out(user))


def _issue_email_verification(db: Session, user: User, email: str) -> None:
    """Replace the account's outstanding verification token and send a fresh link."""
    db.execute(delete(EmailVerificationToken).where(EmailVerificationToken.user_id == user.id))
    raw, digest = sessions.new_token()
    db.add(EmailVerificationToken(
        user_id=user.id,
        email=email,
        token_digest=digest,
        expires_at=utcnow() + EMAIL_VERIFICATION_TTL,
    ))
    db.commit()

    settings = get_settings()
    link = f"{settings.base_url.rstrip('/')}/#/verify-email?token={raw}"
    try:
        get_mailer(settings).send_verification(email, link)
    except Exception:
        # The token remains valid. A signed-in user can request another link.
        log.exception("Email verification delivery failed.")


def _hash(password: str) -> str:
    try:
        return hash_password(password)
    except WeakPasswordError as exc:
        raise HTTPException(422, str(exc))


@router.post("/auth/register", response_model=s.AuthOut, status_code=201)
def register(body: s.RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    key = _client_key(request, "register")
    if registration_limiter.is_blocked(key):
        raise HTTPException(429, "Too many registration attempts. Try again later.")
    registration_limiter.record_failure(key)
    taken = db.scalar(select(User.id).where(or_(
        User.username == body.username,
        User.email == body.email,
        User.pending_email == body.email,
    )))
    if taken:
        raise HTTPException(409, "That username or email is already in use.")
    user = User(username=body.username, email=body.email,
                display_name=(body.display_name or body.username).strip(),
                password_hash=_hash(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That username or email is already in use.")
    raw = start_session(db, user, request)
    set_session_cookie(response, raw)
    _issue_email_verification(db, user, user.email)
    return auth_out(request, user, raw)


@router.post("/auth/login", response_model=s.AuthOut)
def login(body: s.LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ident = body.identifier.strip().lower()
    key = _client_key(request, "login", ident)
    ip_key = _client_key(request, "login-ip")
    if login_ip_limiter.is_blocked(ip_key):
        raise HTTPException(429, "Too many sign-in attempts from this network. Try again later.")
    if limiter.is_blocked(key):
        raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.")
    user = db.scalar(select(User).where(or_(User.username == ident, User.email == ident)))
    # Always run a current-cost dummy verification as well. This keeps missing accounts
    # and accounts with older, cheaper hashes closer in cost to current-hash accounts.
    valid = verify_password(body.password, user.password_hash if user else _dummy_hash())
    verify_password(body.password, _dummy_hash())
    if not (user and valid and user.is_active):
        limiter.record_failure(key)
        login_ip_limiter.record_failure(ip_key)
        raise HTTPException(401, "Invalid username, email or password.")
    limiter.reset(key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
        db.commit()
    raw = start_session(db, user, request)
    set_session_cookie(response, raw)
    return auth_out(request, user, raw)


@router.post("/auth/logout", status_code=204)
def logout(response: Response, row: SessionRow = Depends(current_session), db: Session = Depends(get_db)):
    row.revoked = True
    db.commit()
    clear_session_cookie(response)


@router.get("/me", response_model=s.UserOut)
def me(user: User = Depends(current_user)):
    return user_out(user)


@router.patch("/me", response_model=s.UserOut)
def update_profile(body: s.ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.display_name is not None:
        user.display_name = body.display_name
    db.commit()
    return user_out(user)


@router.post("/me/email", response_model=s.UserOut)
def change_email(body: s.EmailChangeIn, request: Request,
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    account = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if account is None or not account.is_active:
        raise HTTPException(401, "Sign in to continue.")
    if not verify_password(body.current_password, account.password_hash):
        raise HTTPException(403, "Current password is incorrect.")
    key = _client_key(request, "email-verification", str(user.id))
    if email_verification_limiter.is_blocked(key):
        raise HTTPException(429, "Too many verification messages. Try again later.")
    email_verification_limiter.record_attempt(key)

    collision = db.scalar(select(User.id).where(
        User.id != account.id,
        or_(User.email == body.email, User.pending_email == body.email),
    ))
    if collision:
        raise HTTPException(409, "That email address is already in use.")

    if body.email == account.email:
        account.pending_email = None
        target = account.email
    else:
        account.pending_email = body.email
        target = body.email
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That email address is already in use.")
    _issue_email_verification(db, account, target)
    return user_out(account)


@router.post("/auth/email-verification/request", status_code=202)
def request_email_verification(request: Request, user: User = Depends(current_user),
                               db: Session = Depends(get_db)):
    key = _client_key(request, "email-verification", str(user.id))
    if email_verification_limiter.is_blocked(key):
        raise HTTPException(429, "Too many verification messages. Try again later.")
    email_verification_limiter.record_attempt(key)

    account = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if account is None or not account.is_active:
        raise HTTPException(401, "Sign in to continue.")
    if account.email_verified and not account.pending_email:
        return {"detail": "Your email address is already verified."}
    target = account.pending_email or account.email
    _issue_email_verification(db, account, target)
    return {"detail": "A verification link has been sent if mail delivery is configured."}


@router.post("/auth/email-verification/confirm")
def confirm_email_verification(body: s.EmailVerificationConfirmIn, request: Request,
                                db: Session = Depends(get_db)):
    key = _client_key(request, "email-verification-confirm")
    if email_verification_confirm_limiter.is_blocked(key):
        raise HTTPException(429, "Too many verification attempts. Try again later.")
    email_verification_confirm_limiter.record_attempt(key)
    token_digest = sessions.digest(body.token)
    token_hint = db.scalar(select(EmailVerificationToken).where(
        EmailVerificationToken.token_digest == token_digest
    ))
    if token_hint is None:
        raise HTTPException(400, "This verification link is invalid or has expired.")

    # Keep lock order consistent with resend/change-email: account row first,
    # then token row. This avoids a token/account lock inversion.
    account = db.scalar(select(User).where(User.id == token_hint.user_id).with_for_update())
    if account is None or not account.is_active:
        raise HTTPException(400, "This verification link is invalid or has expired.")
    token = db.scalar(select(EmailVerificationToken).where(
        EmailVerificationToken.id == token_hint.id,
        EmailVerificationToken.user_id == account.id,
        EmailVerificationToken.token_digest == token_digest,
    ).with_for_update())
    if token is None or as_utc(token.expires_at) <= utcnow():
        raise HTTPException(400, "This verification link is invalid or has expired.")

    if token.email == account.pending_email:
        account.email = token.email
        account.pending_email = None
        account.email_verified = True
        db.execute(delete(RecoveryToken).where(RecoveryToken.user_id == account.id))
    elif token.email == account.email:
        account.email_verified = True
    else:
        raise HTTPException(400, "This verification link is invalid or has expired.")

    db.execute(delete(EmailVerificationToken).where(EmailVerificationToken.user_id == account.id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That email address is already in use.")
    return {"detail": "Your email address has been verified.", "email": account.email}


@router.get("/me/sessions", response_model=list[s.SessionOut])
def list_sessions(user: User = Depends(current_user), current: SessionRow = Depends(current_session),
                  db: Session = Depends(get_db)):
    """List this account's active sessions without exposing session credentials."""
    rows = db.scalars(
        select(SessionRow)
        .where(SessionRow.user_id == user.id, SessionRow.revoked.is_(False))
        .order_by(SessionRow.created_at.desc())
    ).all()
    now = utcnow()
    active = [
        row for row in rows
        if sessions.is_valid(sessions.SessionTimes(
            as_utc(row.created_at), as_utc(row.last_seen_at), row.revoked
        ), now)
    ]
    return [
        s.SessionOut(
            id=row.id,
            created_at=row.created_at,
            last_seen_at=row.last_seen_at,
            user_agent=row.user_agent,
            current=row.id == current.id,
        )
        for row in active
    ]


@router.delete("/me/sessions/{session_id}", status_code=204)
def revoke_session(session_id: int, response: Response, user: User = Depends(current_user),
                   current: SessionRow = Depends(current_session), db: Session = Depends(get_db)):
    """Revoke one session belonging to the signed-in account."""
    target = db.scalar(select(SessionRow).where(
        SessionRow.id == session_id, SessionRow.user_id == user.id
    ).with_for_update())
    if target is None:
        raise HTTPException(404, "Session not found.")
    target.revoked = True
    db.commit()
    if target.id == current.id:
        clear_session_cookie(response)


@router.post("/me/sessions/revoke-others", response_model=s.SessionsRevokedOut)
def revoke_other_sessions(user: User = Depends(current_user), current: SessionRow = Depends(current_session),
                          db: Session = Depends(get_db)):
    """Sign out every other device while preserving the session making this request."""
    result = db.execute(
        update(SessionRow)
        .where(
            SessionRow.user_id == user.id,
            SessionRow.id != current.id,
            SessionRow.revoked.is_(False),
        )
        .values(revoked=True)
    )
    db.commit()
    return s.SessionsRevokedOut(revoked=result.rowcount or 0)


@router.post("/me/password", status_code=204)
def change_password(body: s.PasswordChangeIn, user: User = Depends(current_user),
                    row: SessionRow = Depends(current_session), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(403, "Current password is incorrect.")
    user.password_hash = _hash(body.new_password)
    db.execute(update(SessionRow).where(SessionRow.user_id == user.id, SessionRow.id != row.id)
               .values(revoked=True))
    db.execute(delete(RecoveryToken).where(RecoveryToken.user_id == user.id))
    db.commit()


@router.delete("/me", status_code=204)
def delete_account(body: s.DeleteAccountIn, response: Response, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(403, "Password is incorrect.")
    db.delete(user)   # cascades remove sessions, workspace, grants, reviews, targets
    db.commit()
    clear_session_cookie(response)


@router.post("/auth/recovery/request", status_code=202)
def recovery_request(body: s.RecoveryRequestIn, request: Request, db: Session = Depends(get_db)):
    """Always answers 202 so the response never reveals whether an account exists."""
    ident = body.identifier.strip().lower()
    key = _client_key(request, "recovery")
    if recovery_limiter.is_blocked(key):
        return {"detail": "If that account exists, a recovery message has been sent."}
    recovery_limiter.record_failure(key)
    # Lock the account row so concurrent requests cannot mint competing
    # recovery tokens for the same account.
    user = db.scalar(select(User).where(
        or_(User.username == ident, User.email == ident)
    ).with_for_update())
    if user and user.is_active and user.email_verified:
        now = utcnow()
        active_token_id = db.scalar(select(RecoveryToken.id).where(
            RecoveryToken.user_id == user.id,
            RecoveryToken.used.is_(False),
            RecoveryToken.expires_at > now,
        ).limit(1))
        # Repeated recovery requests must not invalidate a link already sent to
        # the account owner. Keep one live token and suppress duplicate emails
        # until it expires or is consumed.
        if active_token_id is None:
            db.execute(delete(RecoveryToken).where(RecoveryToken.user_id == user.id))
            raw, digest = sessions.new_token()
            db.add(RecoveryToken(user_id=user.id, token_digest=digest, expires_at=now + RECOVERY_TTL))
            db.commit()
            settings = get_settings()
            # The token travels in the URL fragment so it never reaches server logs.
            link = f"{settings.base_url.rstrip('/')}/#/reset?token={raw}"
            try:
                get_mailer(settings).send_recovery(user.email, link)
            except Exception:
                log.exception("Password recovery email delivery failed.")
    return {"detail": "If that account exists, a recovery message has been sent."}


@router.post("/auth/recovery/confirm", status_code=204)
def recovery_confirm(body: s.RecoveryConfirmIn, request: Request, db: Session = Depends(get_db)):
    key = _client_key(request, "recovery-confirm")
    if confirmation_limiter.is_blocked(key):
        raise HTTPException(429, "Too many recovery attempts. Request a new link later.")
    confirmation_limiter.record_failure(key)
    token_digest = sessions.digest(body.token)
    token_hint = db.scalar(select(RecoveryToken).where(RecoveryToken.token_digest == token_digest))
    if token_hint is None:
        raise HTTPException(400, "This recovery link is invalid or has expired.")
    # Lock the account before the token, matching request, email-change and
    # verification flows to keep database lock ordering consistent.
    user = db.scalar(select(User).where(User.id == token_hint.user_id).with_for_update())
    if user is None or not user.is_active or not user.email_verified:
        raise HTTPException(400, "This recovery link is invalid or has expired.")
    token = db.scalar(select(RecoveryToken).where(
        RecoveryToken.id == token_hint.id,
        RecoveryToken.user_id == user.id,
        RecoveryToken.token_digest == token_digest,
    ).with_for_update())
    if token is None or token.used or as_utc(token.expires_at) <= utcnow():
        raise HTTPException(400, "This recovery link is invalid or has expired.")
    user.password_hash = _hash(body.new_password)
    db.execute(update(SessionRow).where(SessionRow.user_id == user.id).values(revoked=True))
    db.execute(delete(RecoveryToken).where(RecoveryToken.user_id == user.id))
    db.commit()
