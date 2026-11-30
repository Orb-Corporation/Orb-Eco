# Architecture

One FastAPI process (modular monolith) serves `/api` and the static web client.
Routers (`eco.api.*`) are thin; rules live in `eco.core`, `eco.security`, `eco.recommend`
and `eco.services`, and the pure parts have no framework dependency so they stay testable.

- **Catalog:** `apps` rows mirror `AppManifest`; `app_tags` makes category/audience/capability
  filters indexable as the catalog grows. File-based entries sync at startup; community apps
  arrive only through reviewed submissions.
- **Per-user state:** `user_apps` (workspace membership, favourites, order), `app_grants`
  (explicit scopes), `workspace_prefs`, `infra_targets`.
- **Clients:** every capability is an HTTP endpoint (see `/api/docs`), so desktop and mobile
  clients need no server changes.
- **Extension points:** integration adapters (`eco.integrations`), mail delivery
  (`eco.services.mail`), `infra_targets` for BYOI. Eco Hosting/Sync/Connect are not implemented.
