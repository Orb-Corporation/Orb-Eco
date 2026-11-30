# Orb Eco

A unified, modular, proprietary application platform: one identity (Eco ID), one store,
one workspace, and a recommendation flow (Surprise Me).

**Product status:** Orb Eco is proprietary software developed by Orb Corporation. The GitHub
repository is currently public, so its source is publicly viewable; this notice does not change
repository visibility. Restrict the repository to private before committing material that must
remain confidential.

**Stack:** Python FastAPI, SQLAlchemy 2 + Alembic, PostgreSQL in production, SQLite for local
development and tests. Modular monolith. API-first: the web client in `web/` is a plain
ES-module app (no build step) using HttpOnly cookie sessions; desktop and mobile clients use the
same documented `/api` endpoints with `Authorization: Bearer <token>` from `/api/auth/login`.

## Status: read this first

GitHub Actions checks Python compilation, browser JavaScript syntax, unit tests,
API integration tests and Alembic schema parity on pushes and pull requests.

| Area | State |
|---|---|
| Authentication, active-session controls, manifest validation, catalog and recommendations | Covered by automated tests |
| Store, workspace, admin review and lifecycle APIs | Covered by API tests |
| Browser JavaScript | Syntax-checked in CI |
| Render / Docker production environment | Must still be verified with the deployed service and its environment variables |
| Real Orb adapters, OIDC, cross-app authorization, sync and hosting | Not implemented |

A green CI run verifies the automated test suite only. It is not a penetration test, load test,
or confirmation that your Render environment is configured correctly.

See [`docs/SECURITY.md`](docs/SECURITY.md) for the implemented controls, known security boundaries,
and the checklist that must be completed before public production use.

## Run locally

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env
export PYTHONPATH=src
alembic upgrade head
uvicorn eco.main:app --reload        # http://localhost:8000, API docs at /api/docs
pytest                                # runs unit and API tests
python -m eco.cli promote <username>  # grant admin access to the submission-review screen
```

Production: copy `.env.example` to `.env`, set `POSTGRES_PASSWORD` and
`ECO_BASE_URL=https://your-public-host`, then run `docker compose up --build`. The Compose
stack forces Secure cookies and provisions PostgreSQL. Put it behind HTTPS.

## What is honest about the current catalog

`catalog/*.json` holds only real entries. LibreOffice is an **external** app: Eco keeps a
shortcut and opens its website; it never installs or detects it. OrbOffice is also external:
Eco opens its official release page, while installation and documents stay local to the user's
Windows device. AEGIS, Spes and Flow remain **listed only** until their integration contracts
are verified. See `docs/INTEGRATIONS.md`.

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

- scrypt password hashes; only SHA-256 digests of session, recovery and email-verification tokens are stored.
- HttpOnly, SameSite=Strict session cookie; the browser receives no raw bearer token. Users can inspect and revoke active sessions. State-changing requests need `X-Eco-Client` for cookie sessions or a Bearer token for non-browser clients.
- Login, registration, recovery, recovery-confirm and email-verification attempts are rate limited in memory per process. Add a shared proxy/Redis limiter for multi-worker or horizontally scaled deployments.
- Email addresses use a single-use, 24-hour verification link. Email changes keep the old address active until the new address is verified. Password recovery is sent only to verified email addresses; recovery tokens expire in 30 minutes and links use the URL fragment.
- Eco stores explicit per-app scope choices and validates them against each manifest. Runtime enforcement, delegated tokens and cross-app authorization are not implemented yet; do not use stored grants as a security boundary.
- Community submissions are limited to 64 KiB, ten attempts per account per hour, and five pending submissions per user. Manifests are validated against the full dependency graph, forced to `verified=false`, and published only after an admin reviews the full manifest in the Review screen.
- CSP restricts scripts and styles to the same origin (the Swagger page at `/api/docs` is exempt because it loads from a CDN).

## Not built yet

OAuth2/OIDC (the token model leaves room for it), Eco Hosting/Sync/Connect, Orb Hosted services,
real BYOI deployment (targets are stored as configuration only), and any integration adapter for an Orb app.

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

Production startup refuses SQLite and requires PostgreSQL, HTTPS base URLs and Secure cookies.
SMTP is optional in development but required in production for email verification and password recovery. Configure `ECO_SMTP_USE_SSL=true` for implicit TLS (commonly port 465), or leave it false for STARTTLS (commonly port 587). The app validates that SMTP credentials are supplied as a pair. In Docker Compose,
the SMTP host, port, username, password and sender are passed through from the environment.

## Current engineering boundaries

- An app marked `listed_only` is a catalog entry, not an installable app.
- External apps are saved as links; Eco does not install them.
- An integrated app needs an adapter. An update is only reported as available when that
  adapter implements an actual `on_update(user_id, old_version, new_version)` handler.
- Permission grants are stored only for integrated apps; a full cross-app authorization
  protocol is still future work.
- The current login/recovery/verification rate limiters are in-memory and per process. Multi-worker or
  horizontally scaled deployments still need a shared limiter at the proxy or Redis layer.
- Accounts created before the email-verification migration are marked unverified; users can sign in
  and request a verification link from Settings, but cannot receive password-recovery mail until verified.
