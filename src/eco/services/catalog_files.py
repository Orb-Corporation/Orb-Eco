"""Load application manifests from JSON files (no database needed)."""
from __future__ import annotations

import json
from pathlib import Path

from eco.core.manifest import AppManifest


class CatalogError(ValueError):
    pass


def load_manifests(directory: Path) -> list[AppManifest]:
    manifests: list[AppManifest] = []
    errors: list[str] = []
    seen: set[str] = set()
    for path in sorted(Path(directory).glob("*.json")):
        try:
            manifest = AppManifest.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            errors.append(f"{path.name}: {exc}")
            continue
        if manifest.id in seen:
            errors.append(f"{path.name}: duplicate application id '{manifest.id}'")
            continue
        seen.add(manifest.id)
        manifests.append(manifest)
    by_id = {m.id: m for m in manifests}
    for m in manifests:
        for dep in m.dependencies:
            if dep not in by_id:
                errors.append(f"{m.id}: dependency '{dep}' is not in the catalog")

    # Reject cycles so recommendations and installation order remain deterministic.
    visited: set[str] = set()
    visiting: list[str] = []
    reported_cycles: set[tuple[str, ...]] = set()

    def visit(app_id: str) -> None:
        if app_id in visited:
            return
        if app_id in visiting:
            cycle = visiting[visiting.index(app_id):] + [app_id]
            signature = tuple(cycle)
            if signature not in reported_cycles:
                reported_cycles.add(signature)
                errors.append("dependency cycle: " + " -> ".join(cycle))
            return
        visiting.append(app_id)
        for dep_id in by_id[app_id].dependencies:
            if dep_id in by_id:
                visit(dep_id)
        visiting.pop()
        visited.add(app_id)

    for app_id in sorted(by_id):
        visit(app_id)
    if errors:
        raise CatalogError("; ".join(errors))
    return manifests
