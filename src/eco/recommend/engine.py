"""Surprise Me recommendation engine.

Pure function over real catalog metadata. It never installs applications and
never grants permissions; it only proposes a bounded package for user approval.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from eco.core.manifest import AppManifest, Availability
from eco.integrations import registry

ECO_API_VERSION = 1
MAX_RECOMMENDATION_ITEMS = 200
MAX_RECOMMENDATION_LIMIT = 100


@dataclass(frozen=True)
class Item:
    app: AppManifest
    score: int
    reasons: tuple[str, ...]
    required_by: tuple[str, ...] = ()
    actionable: bool = True


@dataclass
class Package:
    audience: str
    needs: tuple[str, ...]
    items: list[Item] = field(default_factory=list)
    unresolved_dependencies: dict[str, list[str]] = field(default_factory=dict)
    skipped_incompatible: list[str] = field(default_factory=list)


def recommend(catalog: list[AppManifest], audience: str, needs: tuple[str, ...] = (),
              limit: int = 8) -> Package:
    if limit < 1 or limit > MAX_RECOMMENDATION_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_RECOMMENDATION_LIMIT}")
    audience = audience.strip().lower()
    needs = tuple(dict.fromkeys(n.strip().lower() for n in needs if n.strip()))
    by_id = {app.id: app for app in catalog}
    package = Package(audience=audience, needs=needs)

    scored: list[Item] = []
    for app in catalog:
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
        if app.min_eco_api > ECO_API_VERSION:
            package.skipped_incompatible.append(app.id)
            continue
        if app.verified:
            score += 1
        scored.append(Item(
            app, score, tuple(reasons),
            actionable=(app.availability is not Availability.LISTED_ONLY
                        and (app.availability is not Availability.INTEGRATED or registry.get(app.id) is not None)),
        ))

    # Deterministic ranking: score descending, then name and ID ascending.
    scored.sort(key=lambda item: (-item.score, item.app.name.lower(), item.app.id))
    chosen = scored[:limit]

    # Resolve the dependency closure with iterative DFS. A recursion-based walk
    # can hit Python's recursion limit on a long chain from a reviewed manifest.
    items_by_id = {item.app.id: item for item in chosen}
    extra_order: list[str] = []
    required_by: dict[str, list[str]] = {}
    unresolved: dict[str, list[str]] = {}
    expanded: set[str] = set()
    visiting: set[str] = set()

    for root in chosen:
        stack: list[tuple[str, bool]] = [(root.app.id, False)]
        while stack:
            app_id, exiting = stack.pop()
            if exiting:
                visiting.discard(app_id)
                expanded.add(app_id)
                continue
            if app_id in expanded or app_id in visiting:
                continue

            parent = by_id.get(app_id)
            if parent is None:
                continue
            visiting.add(app_id)
            stack.append((app_id, True))

            # Reverse push order to preserve the manifest's original dependency
            # order during depth-first traversal.
            for dep_id in reversed(parent.dependencies):
                dep = by_id.get(dep_id)
                if dep is None:
                    unresolved.setdefault(parent.id, []).append(dep_id)
                    continue
                if dep.min_eco_api > ECO_API_VERSION:
                    package.skipped_incompatible.append(dep.id)
                    unresolved.setdefault(parent.id, []).append(dep_id)
                    continue
                if dep_id in visiting:
                    unresolved.setdefault(parent.id, []).append(dep_id)
                    continue

                parents = required_by.setdefault(dep_id, [])
                if parent.id not in parents:
                    parents.append(parent.id)

                if dep_id not in items_by_id:
                    if len(items_by_id) >= MAX_RECOMMENDATION_ITEMS:
                        unresolved.setdefault(parent.id, []).append(dep_id)
                        continue
                    items_by_id[dep_id] = Item(
                        dep, 0, (f"Required by {parent.name}",),
                        actionable=(dep.availability is not Availability.LISTED_ONLY
                                    and (dep.availability is not Availability.INTEGRATED or registry.get(dep.id) is not None)),
                    )
                    extra_order.append(dep_id)

                if dep_id not in expanded and dep_id not in visiting:
                    stack.append((dep_id, False))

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
        app_id: sorted(set(dependencies)) for app_id, dependencies in unresolved.items()
    }
    package.skipped_incompatible = sorted(set(package.skipped_incompatible))
    return package
