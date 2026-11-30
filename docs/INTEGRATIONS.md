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
3. Test it against the real application before marking anything as connected.

## Orb projects

| Project | Status in this release |
|---|---|
| OrbOffice | Listed only. Planned native office; LibreOffice is the external option meanwhile |
| AEGIS | Listed only. Repository not inspected (may be private) |
| Spes | Listed only. Development paused; integration point reserved |
| Flow | Listed only. Capabilities not verified |
| Fileway, Universal Viewer, TASH, Secure-Lang | Not inspected; not listed |
| Orb! | Reference only; untouched |

When repository access is available, inspect each one, then update its catalog entry's
summary, capabilities and audiences from what it actually does.
