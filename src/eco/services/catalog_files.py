"""Load and validate application manifests from JSON files."""
from __future__ import annotations

import json
from pathlib import Path

from eco.core.manifest import AppManifest


class CatalogError(ValueError):
    pass


def validate_manifest_graph(manifests: list[AppManifest]) -> None:
    """Validate dependency references and cycles using iterative DFS."""
    errors: list[str] = []
    by_id: dict[str, AppManifest] = {}
    for manifest in manifests:
        if manifest.id in by_id:
            errors.append(f"duplicate application id '{manifest.id}'")
        else:
            by_id[manifest.id] = manifest

    for manifest in manifests:
        for dependency in manifest.dependencies:
            if dependency not in by_id:
                errors.append(f"{manifest.id}: dependency '{dependency}' is not in the catalog")

    # State: absent = unseen, 1 = on current DFS path, 2 = fully visited.
    state: dict[str, int] = {}
    path: list[str] = []
    path_positions: dict[str, int] = {}
    reported_cycles: set[frozenset[str]] = set()

    for start in sorted(by_id):
        if state.get(start) == 2:
            continue
        state[start] = 1
        path.append(start)
        path_positions[start] = 0
        stack: list[tuple[str, object]] = [(start, iter(by_id[start].dependencies))]

        while stack:
            app_id, dependencies = stack[-1]
            try:
                dependency = next(dependencies)
            except StopIteration:
                stack.pop()
                state[app_id] = 2
                path_positions.pop(app_id, None)
                path.pop()
                continue

            if dependency not in by_id:
                continue
            dependency_state = state.get(dependency, 0)
            if dependency_state == 1:
                cycle = path[path_positions[dependency]:] + [dependency]
                signature = frozenset(cycle[:-1])
                if signature not in reported_cycles:
                    reported_cycles.add(signature)
                    errors.append("dependency cycle: " + " -> ".join(cycle))
            elif dependency_state == 0:
                state[dependency] = 1
                path_positions[dependency] = len(path)
                path.append(dependency)
                stack.append((dependency, iter(by_id[dependency].dependencies)))

    if errors:
        raise CatalogError("; ".join(errors))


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
    if errors:
        raise CatalogError("; ".join(errors))
    validate_manifest_graph(manifests)
    return manifests
