# Integrating applications

## Models

| Availability | Meaning | What Eco does |
|---|---|---|
| `integrated` | Talks to Eco Core through an adapter | Installs only if an adapter is registered; tracks version and updates |
| `external` | Runs on its own | Keeps a shortcut and opens `launch_url`. Never claims it is installed |
| `listed_only` | Shown for discovery | Cannot be added or launched |

## Adding an integrated app

1. Add `catalog/<id>.json` with `availability: "integrated"` and its permission scopes.
2. Implement `eco.integrations.registry.IntegrationAdapter` (`on_install`, `on_uninstall`,
   `launch_route`, `health`) in its own module and call `register()` at startup.
3. Return only a local Eco route beginning with one `/` from `launch_route`; external URLs and
   malformed paths are rejected.
4. Implement `on_update(user_id, old_version, new_version)` to opt into the optional
   `UpdatableIntegrationAdapter` contract. Eco will not advertise or perform updates without it.
5. Test installation, launch, removal, update and health behavior against the real application.

**Important:** the permission choices saved in `app_grants` are not yet passed as scoped
credentials to adapters. They are user preferences, not runtime enforcement or an authorization
boundary. Do not claim that an integrated app is isolated by these records.

## Orb projects

| Project | Status in this release |
|---|---|
| OrbOffice | External. Opens the official Windows installer release page; Eco does not install it or access local documents |
| AEGIS | Listed only. Repository not inspected (may be private) |
| Spes | Listed only. Development paused; integration point reserved |
| Flow | Listed only. Capabilities not verified |
| Fileway, Universal Viewer, TASH, Secure-Lang | Not inspected; not listed |
| Orb! | Reference only; untouched |

When repository access is available, inspect each one, then update its catalog entry's
summary, capabilities and audiences from what it actually does.
