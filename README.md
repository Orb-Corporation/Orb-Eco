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
| Security, manifest validation, catalog loading, recommendations | Unit-tested |
| API routers, account flows, workspace and store behavior | API tests included |
| Alembic schema parity | Migration test included |
| Render / Docker production deployment | Requires environment-specific validation |
| Real Orb application adapters, OIDC, sync and hosting | Not implemented yet |

GitHub Actions runs the full Python test suite on pushes and pull requests. A green workflow
is the acceptance signal; this repository has not been independently load-tested or security-audited.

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


## Deploy on Render

Create a **Web Service** (not a Static Site). Install the package so the `eco` module and
its dependencies are available.

- **Build Command:** `pip install .`
- **Start Command:** `alembic upgrade head && uvicorn eco.main:app --host 0.0.0.0 --port $PORT --proxy-headers`
- **Environment:** `ECO_ENVIRONMENT=production`
- **Cookies:** `ECO_SECURE_COOKIES=true`
- **Public URL:** Set `ECO_BASE_URL` to the service's HTTPS address, for example
  `https://orb-eco.onrender.com`.
- **Database:** Attach Render PostgreSQL and set `ECO_DATABASE_URL` to its internal
  connection URL. Both `postgres://` and `postgresql://` are normalized to the installed
  psycopg 3 driver automatically. Do not rely on the service's local SQLite file for
  production user data: ephemeral filesystems can be reset during deploys or restarts.

The app logs a warning when production is configured with SQLite or without SMTP. Password
recovery links will not be delivered until SMTP settings are configured. In Docker Compose,
the SMTP host, port, username, password and sender are passed through from the environment.

## Current engineering boundaries

- An app marked `listed_only` is a catalog entry, not an installable app.
- External apps are saved as links; Eco does not install them.
- An integrated app needs an adapter. An update is only reported as available when that
  adapter implements an actual `on_update(user_id, old_version, new_version)` handler.
- Permission grants are stored only for integrated apps; a full cross-app authorization
  protocol is still future work.
- The current login/recovery rate limiters are in-memory and per process. Multi-worker or
  horizontally scaled deployments still need a shared limiter at the proxy or Redis layer.
