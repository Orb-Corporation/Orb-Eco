"""Surprise Me recommendation engine.

Pure function over real catalog metadata: audiences, capabilities, categories,
dependencies and compatibility. It never installs anything and never grants
permissions; it only proposes a package the user can edit and must approve.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from eco.core.manifest import AppManifest, Availability

ECO_API_VERSION = 1


@dataclass(frozen=True)
class Item:
    app: AppManifest
    score: int
    reasons: tuple[str, ...]
    required_by: tuple[str, ...] = ()   # set when pulled in as a dependency
    actionable: bool = True             # False when only listed, not installable


@dataclass
class Package:
    audience: str
    needs: tuple[str, ...]
    items: list[Item] = field(default_factory=list)
    unresolved_dependencies: dict[str, list[str]] = field(default_factory=dict)
    skipped_incompatible: list[str] = field(default_factory=list)


def recommend(catalog: list[AppManifest], audience: str, needs: tuple[str, ...] = (),
              limit: int = 8) -> Package:
    if limit < 1:
        raise ValueError("limit must be positive")
    audience = audience.strip().lower()
    needs = tuple(dict.fromkeys(n.strip().lower() for n in needs if n.strip()))
    by_id = {a.id: a for a in catalog}
    package = Package(audience=audience, needs=needs)

    scored: list[Item] = []
    for app in catalog:
        if app.min_eco_api > ECO_API_VERSION:
            package.skipped_incompatible.append(app.id)
            continue
        reasons: list[str] = []
        score = 0
        if audience in app.audiences:
            score += 3
            reasons.append(f"Built for {audience}")
        for need in needs:
            if need in app.capabilities or need in app.categories:
                score += 2
                reasons.append(f"Covers {need}")
        if score == 0:
            continue
        if app.verified:
            score += 1
        scored.append(Item(app, score, tuple(reasons),
                           actionable=app.availability is not Availability.LISTED_ONLY))

    # Deterministic order: score desc, then name, so results are stable.
    scored.sort(key=lambda i: (-i.score, i.app.name.lower(), i.app.id))
    chosen = scored[:limit]
    chosen_ids = {i.app.id for i in chosen}

    # Resolve the complete dependency closure, not only one level.
    items_by_id = {item.app.id: item for item in chosen}
    extra_order: list[str] = []
    required_by: dict[str, list[str]] = {}
    unresolved: dict[str, list[str]] = {}
    expanded: set[str] = set()
    visiting: list[str] = []

    def expand(parent: AppManifest) -> None:
        if parent.id in expanded or parent.id in visiting:
            return
        visiting.append(parent.id)
        for dep_id in parent.dependencies:
            dep = by_id.get(dep_id)
            if dep is None:
                unresolved.setdefault(parent.id, []).append(dep_id)
                continue
            if dep.min_eco_api > ECO_API_VERSION:
                package.skipped_incompatible.append(dep.id)
                unresolved.setdefault(parent.id, []).append(dep.id)
                continue
            if dep_id in visiting:
                unresolved.setdefault(parent.id, []).append(dep_id)
                continue

            parents = required_by.setdefault(dep_id, [])
            if parent.id not in parents:
                parents.append(parent.id)
            if dep_id not in items_by_id:
                items_by_id[dep_id] = Item(
                    dep, 0, (f"Required by {parent.name}",),
                    actionable=dep.availability is not Availability.LISTED_ONLY)
                extra_order.append(dep_id)
            expand(dep)
        visiting.pop()
        expanded.add(parent.id)

    for item in chosen:
        expand(item.app)

    package.items = [
        Item(item.app, item.score, item.reasons,
             tuple(required_by.get(item.app.id, item.required_by)), item.actionable)
        for item in chosen
    ] + [
        Item(items_by_id[app_id].app, items_by_id[app_id].score, items_by_id[app_id].reasons,
             tuple(required_by.get(app_id, ())), items_by_id[app_id].actionable)
        for app_id in extra_order
    ]
    package.unresolved_dependencies = {
        app_id: sorted(set(deps)) for app_id, deps in unresolved.items()
    }
    package.skipped_incompatible = sorted(set(package.skipped_incompatible))
    return package
