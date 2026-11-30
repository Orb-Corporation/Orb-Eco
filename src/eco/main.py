"""Eco Core application factory: one modular monolith serving the API and the web client."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from eco.api import apps, auth, infra, store, surprise, workspace
from eco.config import get_settings
from eco.db import get_db, get_sessionmaker
from eco.recommend.engine import ECO_API_VERSION
from eco.services.catalog import sync_catalog
from eco.services.catalog_files import load_manifests

log = logging.getLogger("eco")
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
MAX_SUBMISSION_BODY_BYTES = 64 * 1024
MAX_API_BODY_BYTES = 1024 * 1024


class ApiBodyLimitMiddleware:
    """Reject oversized API bodies before JSON parsing, including chunked requests."""

    def __init__(self, app, max_bytes: int = MAX_API_BODY_BYTES,
                 submission_max_bytes: int = MAX_SUBMISSION_BODY_BYTES):
        self.app = app
        self.max_bytes = max_bytes
        self.submission_max_bytes = submission_max_bytes

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or not scope.get("path", "").startswith("/api/"):
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        max_bytes = self.submission_max_bytes if path == "/api/submissions" else self.max_bytes
        headers = dict(scope.get("headers", []))
        raw_length = headers.get(b"content-length")
        limit_message = ("Application manifests must be 64 KiB or smaller."
                         if path == "/api/submissions" else "API request bodies must be 1 MiB or smaller.")
        if raw_length:
            try:
                if int(raw_length) > max_bytes:
                    await self._reject(send, limit_message)
                    return
            except ValueError:
                await self._reject(send, limit_message)
                return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message.get("type") == "http.request":
                received += len(message.get("body", b""))
                if received > max_bytes:
                    raise ValueError("submission request body exceeds the configured size limit")
            return message

        response_started = False

        async def tracked_send(message):
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except ValueError as exc:
            if str(exc) != "submission request body exceeds the configured size limit" or response_started:
                raise
            await self._reject(send, limit_message)

    async def _reject(self, send, message: str):
        import json
        body = json.dumps({"detail": message}, separators=(",", ":")).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
                (b"cache-control", b"no-store"),
            ],
        })
        await send({"type": "http.response.body", "body": body})


def validate_production_settings(settings) -> None:
    if not settings.is_production:
        return
    if not settings.secure_cookies:
        raise RuntimeError("ECO_SECURE_COOKIES must be true in production.")
    if not settings.base_url.lower().startswith("https://"):
        raise RuntimeError("ECO_BASE_URL must use https:// in production.")
    if settings.database_url.lower().startswith("sqlite"):
        raise RuntimeError("Production requires PostgreSQL. SQLite is only supported for development and tests.")
    if not settings.database_url.lower().startswith(("postgresql+psycopg://", "postgresql://")):
        raise RuntimeError("Production ECO_DATABASE_URL must use PostgreSQL with the psycopg driver.")


CSP = ("default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self'; "
       "connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    validate_production_settings(settings)
    if settings.is_production and not settings.smtp_host:
        log.warning("SMTP is not configured; email verification and password recovery messages cannot be delivered.")
    if not settings.web_dir.is_dir():
        raise RuntimeError(f"Web directory does not exist: {settings.web_dir}")
    with get_sessionmaker()() as db:
        count = sync_catalog(db, load_manifests(settings.catalog_dir))
        log.info("Catalog synced: %s applications", count)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Orb Eco API", version="0.1.0", lifespan=lifespan,
        description="One API for the Eco web, desktop and mobile clients. Browser clients use an "
                    "HttpOnly session cookie and must send the header `X-Eco-Client`; other clients "
                    "use `Authorization: Bearer <token>` from /api/auth/login.",
        docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

    app.add_middleware(ApiBodyLimitMiddleware)

    @app.middleware("http")
    async def security(request: Request, call_next):
        # CSRF defence: browsers cannot add custom headers cross-site without a CORS
        # preflight (which this server never approves), so requiring one blocks forged requests.
        authorization = request.headers.get("authorization", "")
        has_bearer = authorization.lower().startswith("bearer ") and bool(authorization[7:].strip())
        if (request.method in UNSAFE and request.url.path.startswith("/api")
                and not has_bearer and not request.headers.get("x-eco-client")):
            response = JSONResponse({"detail": "Missing X-Eco-Client header."}, status_code=403)
        else:
            response = await call_next(request)
        if not request.url.path.startswith("/api/docs"):   # Swagger UI loads scripts from a CDN
            response.headers["Content-Security-Policy"] = CSP
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if settings.is_production:
            response.headers.setdefault("Strict-Transport-Security", "max-age=15552000")
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        parts = []
        for err in exc.errors():
            field = ".".join(str(p) for p in err["loc"] if p not in ("body", "query", "path"))
            parts.append(f"{field}: {err['msg']}" if field else err["msg"])
        return JSONResponse({"detail": "; ".join(parts) or "Invalid request."}, status_code=422)

    @app.get("/api/health", tags=["system"])
    def health():
        return {"status": "ok", "api_version": ECO_API_VERSION}

    @app.get("/api/health/ready", tags=["system"])
    def readiness(db: Session = Depends(get_db)):
        db.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}

    for module in (auth, store, apps, workspace, surprise, infra):
        app.include_router(module.router)

    app.mount("/", StaticFiles(directory=settings.web_dir, html=True), name="web")
    return app


app = create_app()
