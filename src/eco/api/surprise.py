"""Surprise Me: recommend a package from real catalog metadata; apply only on approval."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from eco.api import schemas as s
from eco.api.common import rating_map, to_app_out
from eco.api.deps import current_user, optional_user
from eco.db import get_db
from eco.models import AppRow, AppTag, User
from eco.recommend.engine import recommend
from eco.services import lifecycle
from eco.services.catalog import row_to_manifest

router = APIRouter(prefix="/api/surprise", tags=["surprise-me"])

# Usage categories offered by the product. The count shows how many catalog apps
# actually serve each one, so categories with nothing to offer are visible as such.
AUDIENCES = ["manufacturing", "digital-agencies", "education", "retail", "freelancing",
             "personal-productivity", "software-development", "logistics", "finance",
             "construction", "small-business"]


@router.get("/options")
def options(db: Session = Depends(get_db)):
    published = select(AppRow.id).where(AppRow.published.is_(True))
    rows = db.execute(select(AppTag.kind, AppTag.value, func.count()).where(
        AppTag.kind.in_(["audience", "capability"]), AppTag.app_id.in_(published))
        .group_by(AppTag.kind, AppTag.value)).all()
    counts = {(k, v): n for k, v, n in rows}
    audiences = sorted({*AUDIENCES, *(v for (k, v) in counts if k == "audience")})
    return {"audiences": [{"id": a, "app_count": counts.get(("audience", a), 0)} for a in audiences],
            "needs": sorted(v for (k, v) in counts if k == "capability")}


@router.post("/recommend", response_model=s.RecommendOut)
def make_recommendation(body: s.RecommendIn, user: User | None = Depends(optional_user),
                        db: Session = Depends(get_db)):
    rows = {r.id: r for r in db.scalars(select(AppRow).where(AppRow.published.is_(True)))}
    package = recommend([row_to_manifest(r) for r in rows.values()], body.audience, tuple(body.needs))
    ratings = rating_map(db, [i.app.id for i in package.items])
    return s.RecommendOut(
        audience=package.audience, needs=list(package.needs),
        items=[s.RecommendedItem(app=to_app_out(rows[i.app.id], ratings), score=i.score,
                                 reasons=list(i.reasons), required_by=list(i.required_by),
                                 actionable=i.actionable) for i in package.items],
        unresolved_dependencies=package.unresolved_dependencies,
        skipped_incompatible=package.skipped_incompatible)


@router.post("/apply", response_model=list[s.ApplyResult])
def apply_package(body: s.ApplyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Add the approved apps to the workspace. Grants no permissions."""
    if body.approved is not True:
        raise HTTPException(422, "Explicit approval is required.")
    pending = list(dict.fromkeys(body.app_ids))
    results: dict[str, s.ApplyResult] = {}
    progress = True
    while pending and progress:           # several passes so dependencies go in first
        progress, still = False, []
        for app_id in pending:
            app = db.get(AppRow, app_id)
            if app is None or not app.published:
                results[app_id] = s.ApplyResult(app_id=app_id, status="skipped", detail="Not found in the catalog.")
                progress = True
                continue
            try:
                with db.begin_nested():
                    _, created = lifecycle.install(db, user.id, app)
                results[app_id] = s.ApplyResult(
                    app_id=app_id, status="added" if created else "already_added",
                    detail=("Shortcut added. Eco does not install external apps." if app.availability == "external"
                            else "Enabled." if created else "Already in your workspace."))
                progress = True
            except lifecycle.LifecycleError as exc:
                if "required applications first" in exc.message and any(
                        d in pending for d in (app.dependencies or [])):
                    still.append(app_id)    # retry after its dependency is added
                else:
                    results[app_id] = s.ApplyResult(app_id=app_id, status="skipped", detail=exc.message)
                    progress = True
        pending = still
    for app_id in pending:
        results[app_id] = s.ApplyResult(app_id=app_id, status="skipped",
                                        detail="A required application was not approved or could not be added.")
    db.commit()
    return [results[a] for a in dict.fromkeys(body.app_ids)]
