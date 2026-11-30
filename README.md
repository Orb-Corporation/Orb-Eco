# Orb Eco

A unified, modular, open-source application ecosystem: one identity (Eco ID), one store,
one workspace, and a recommendation flow (Surprise Me).

**Stack:** Python FastAPI, SQLAlchemy 2 + Alembic, PostgreSQL in production, SQLite for local
development and tests. Modular monolith. API-first: the web client in `web/` is a plain
ES-module app (no build step) that only talks to the documented `/api`, so desktop and mobile
clients can use the same endpoints (`Authorization: Bearer <token>` from `/api/auth/login`).

## Status: read this first

This code was written in an environment with no network access, so FastAPI, SQLAlchemy,
Alembic and pytest could not be installed. What has and has not been run:

| Area | State |
|---|---|
| Manifest validation, password hashing, sessions, scopes, rate limiter, catalog loader, recommendation engine | **Tested** (30 unittest tests pass) |
| All Python and JavaScript files | Syntax-checked only |
| Database models, Alembic migration, API routers, app factory, web UI | **Written, not executed** |
| API tests (`tests/api/`), migration test, Docker/Compose files | **Written, execution pending** |

Do not treat the pending areas as working until you have run the commands below. Expect to
fix some defects on first run.

## Run locally

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env
export PYTHONPATH=src
alembic upgrade head
uvicorn eco.main:app --reload        # http://localhost:8000, API docs at /api/docs
pytest                                # runs unit and API tests
python -m eco.cli promote <username>  # make an administrator (reviews submissions)
```

Production: `cp .env.example .env`, set `POSTGRES_PASSWORD` and `ECO_BASE_URL`, then
`docker compose up --build`. Put it behind HTTPS (cookies are `Secure` by default there).

## What is honest about the current catalog

`catalog/*.json` holds only real entries. LibreOffice is an **external** app: Eco keeps a
shortcut and opens its website; it never installs or detects it. OrbOffice, AEGIS, Spes and Flow
are **listed only**: their repositories were not inspected, so no integration is claimed and
they cannot be installed. See `docs/INTEGRATIONS.md`.

## Layout

```
src/eco/core/          manifest contract (AppManifest)
src/eco/security/      scrypt passwords, session tokens, scopes, login limiter
src/eco/recommend/     Surprise Me engine (pure, tested)
src/eco/services/      catalog sync, lifecycle (add/remove/launch/update), mail
src/eco/integrations/  adapter interface and registry for integrated apps
src/eco/api/           routers: auth, store, apps, workspace, surprise, infra
migrations/            Alembic (0001_initial)
web/                   responsive web client
```

## Security notes

- scrypt password hashes; only SHA-256 digests of session and recovery tokens are stored.
- HttpOnly, SameSite=Strict session cookie; state-changing requests need `X-Eco-Client` (or a Bearer token).
- Login failures are rate limited per IP+account (in-memory, per process; add a shared limiter when running several workers).
- Recovery always answers 202, tokens expire in 30 minutes, and links use the URL fragment.
- An Eco ID grants nothing by itself: permissions are explicit per-app scopes the user sets, limited to what the app declares.
- Community submissions are validated, forced to `verified=false`, and published only after a human approves them.
- CSP restricts scripts and styles to the same origin (the Swagger page at `/api/docs` is exempt because it loads from a CDN).

## Not built yet

OAuth2/OIDC (the token model leaves room for it), Eco Hosting/Sync/Connect, Orb Hosted services,
real BYOI deployment (targets are stored as configuration only), email verification, and any
integration adapter for an Orb app.
