# Security model and release checklist

This document describes the security controls that exist in the current Orb Eco codebase and, just as importantly, the controls that do not exist yet. A green CI run is not a security audit.

## Controls currently implemented

### Identity and sessions

- Passwords are stored as scrypt hashes with per-password random salts. Verification rejects malformed hash records and bounds the stored scrypt parameters before invoking the KDF.
- Session, password-recovery and email-verification tokens are generated with a cryptographically secure random source. Only SHA-256 digests are stored in the database.
- Browser authentication uses an HttpOnly, SameSite=Strict cookie. The browser receives no raw bearer token. Desktop/mobile clients can use a bearer token returned by the login API.
- Sessions expire after seven days of inactivity or 30 days after creation. Users can list active sessions and revoke individual devices or all other sessions. Logout revokes the current session; password changes revoke other sessions; password recovery revokes all sessions.
- Email ownership is verified with a single-use, 24-hour token. Only the token digest is stored. Email changes are staged: the existing address remains active until the new address is verified.
- Recovery tokens expire after 30 minutes. Repeated requests do not invalidate an active token or send duplicate messages while that token remains valid. Recovery responses do not reveal whether an account exists; recovery messages are sent only to verified addresses.

### Request and browser protections

- Unsafe API requests require a non-empty `X-Eco-Client` header for cookie-authenticated clients or a non-empty Bearer authorization header for native clients.
- API request bodies are capped at 1 MiB; community-submission bodies are capped at 64 KiB before JSON parsing. Both declared Content-Length and streamed bodies are checked.
- API responses set `Cache-Control: no-store`. The application sets a same-origin Content Security Policy, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and a restrictive Permissions Policy. HSTS is enabled in production.
- User-supplied text is rendered through DOM text nodes rather than HTML string insertion. External launch links are restricted to HTTP(S).

### Catalog and extensions

- Application manifests validate identifiers, text lengths, tags, permissions, dependencies, and URLs. The catalog rejects unknown dependencies and dependency cycles.
- Community submissions are limited to ten attempts per account per hour and five pending submissions per account, cannot self-verify, and are only published after administrator review. Unknown manifest fields are discarded.
- External applications are links only. Eco does not claim to install or detect them.
- Integrated applications require an adapter. Adapter launch routes are constrained to local Eco routes; adapter exceptions are logged and returned as sanitized errors.
- Saved permission scopes are checked against the scopes declared by the manifest.

### Operational controls

- Production startup requires HTTPS, Secure cookies, and PostgreSQL with the psycopg driver. SQLite is only for development and tests.
- SMTP delivery for verification and recovery uses certificate-verified TLS, supporting both STARTTLS and implicit TLS. Production must configure a working SMTP provider and supply SMTP credentials as a pair.
- The CI workflow compiles Python, syntax-checks browser JavaScript, and runs unit, API, and migration tests.

## Important limitations — not production guarantees

1. **Email verification depends on SMTP delivery.** Production must have a working SMTP provider configured. Accounts that existed before the verification migration are intentionally marked unverified and must verify from Settings before they can receive recovery email. Login remains available while an account is unverified.
2. **No MFA or OIDC/SSO.** Eco ID is currently a first-party account/session system, not an OpenID Connect identity provider.
3. **Scope grants are not enforced at runtime.** `app_grants` stores user choices, but adapters do not receive scoped credentials and there is no delegated-token or cross-app authorization protocol. These records are not a security boundary.
4. **Rate limits are process-local.** They are thread-safe within one process, but multiple workers or instances do not share counters. Put a shared rate limiter at the trusted reverse proxy or use Redis before scaling horizontally. Configure trusted proxy addresses correctly so clients cannot spoof their source IP.
5. **Adapter side effects are not transactionally coupled to PostgreSQL.** An adapter may provision or remove remote state before the database transaction commits. Adapter operations should be idempotent and compensatable. A durable outbox/saga design is needed before relying on integrations for critical data.
6. **No security audit, penetration test, browser end-to-end test, or load test has been performed.** CI exercises the automated test suite only.
7. **No automated backups are managed by Eco.** Configure and test backups/PITR for the attached PostgreSQL service. A backup is not proven until a restore has been tested.
8. **No public privacy notice, terms of service, retention policy, or verified abuse-reporting process is included in this codebase.** Prepare these before accepting public users and real personal data.
9. **No Orb application adapters ship.** OrbOffice, AEGIS, Spes and Flow remain catalog-only until their actual repositories and integration contracts have been inspected and tested.
10. **BYOI/Hosting/Sync are not operational.** Infrastructure targets are saved as configuration only; Eco does not deploy to them or send user data to them.

## Production release checklist

- [ ] Attach a managed PostgreSQL database; use its private/internal connection URL as `ECO_DATABASE_URL`.
- [ ] Set `ECO_ENVIRONMENT=production`, `ECO_SECURE_COOKIES=true`, and `ECO_BASE_URL=https://<your-domain>`.
- [ ] Configure SMTP host, port, credentials, sender, and the correct STARTTLS/implicit-TLS mode; test both a real email-verification message and a password-recovery message.
- [ ] Configure trusted proxy forwarding and a shared rate limiter before using multiple workers or instances.
- [ ] Configure database backups/PITR and perform a restore drill.
- [ ] Set up uptime/health monitoring for `/api/health/ready` and review server logs for secrets or personal data.
- [ ] Review access to the admin account and promote administrators only through trusted shell access.
- [ ] Prepare privacy/terms notices, retention/deletion procedures, and an abuse-reporting process before public registration.
- [ ] Perform an independent security review and browser end-to-end tests before treating the service as production-ready.
- [ ] Do not enable any app as `integrated` until its adapter, update behavior, failure recovery, and runtime authorization have been tested against the real app.
