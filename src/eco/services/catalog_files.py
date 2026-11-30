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
    known = {m.id for m in manifests}
    for m in manifests:
        for dep in m.dependencies:
            if dep not in known:
                errors.append(f"{m.id}: dependency '{dep}' is not in the catalog")
    if errors:
        raise CatalogError("; ".join(errors))
    return manifests
