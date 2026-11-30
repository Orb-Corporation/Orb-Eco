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
    audience = audience.strip().lower()
    needs = tuple(dict.fromkeys(n.strip().lower() for n in needs))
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

    # Pull in dependencies from the real catalog; report any that do not exist.
    extra: list[Item] = []
    for item in list(chosen):
        for dep_id in item.app.dependencies:
            dep = by_id.get(dep_id)
            if dep is None:
                package.unresolved_dependencies.setdefault(item.app.id, []).append(dep_id)
            elif dep_id not in chosen_ids:
                chosen_ids.add(dep_id)
                extra.append(Item(dep, 0, (f"Required by {item.app.name}",),
                                  required_by=(item.app.id,),
                                  actionable=dep.availability is not Availability.LISTED_ONLY))
    package.items = chosen + extra
    return package
