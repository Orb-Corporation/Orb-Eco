"""Eco Core application factory: one modular monolith serving the API and the web client."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from eco.api import apps, auth, infra, store, surprise, workspace
from eco.config import get_settings
from eco.db import get_sessionmaker
from eco.recommend.engine import ECO_API_VERSION
from eco.services.catalog import sync_catalog
from eco.services.catalog_files import load_manifests

log = logging.getLogger("eco")
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
CSP = ("default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self'; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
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

    @app.middleware("http")
    async def security(request: Request, call_next):
        # CSRF defence: browsers cannot add custom headers cross-site without a CORS
        # preflight (which this server never approves), so requiring one blocks forged requests.
        if (request.method in UNSAFE and request.url.path.startswith("/api")
                and not request.headers.get("authorization")
                and not request.headers.get("x-eco-client")):
            return JSONResponse({"detail": "Missing X-Eco-Client header."}, status_code=403)
        response = await call_next(request)
        if not request.url.path.startswith("/api/docs"):   # Swagger UI loads scripts from a CDN
            response.headers["Content-Security-Policy"] = CSP
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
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

    for module in (auth, store, apps, workspace, surprise, infra):
        app.include_router(module.router)

    app.mount("/", StaticFiles(directory=settings.web_dir, html=True), name="web")
    return app


app = create_app()
