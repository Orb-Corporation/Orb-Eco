"""Application management: add, remove, launch, update and permission grants."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from eco.api import schemas as s
from eco.api.common import get_published_app, rating_map, to_app_out
from eco.api.deps import current_user
from eco.core.manifest import Availability
from eco.integrations import registry
from eco.db import get_db
from eco.models import AppGrant, AppRow, User, UserApp
from eco.security import scopes as scope_rules
from eco.services import lifecycle
from eco.services.catalog import row_to_manifest

router = APIRouter(prefix="/api/apps", tags=["applications"])


def _guard(call):
    try:
        return call()
    except lifecycle.LifecycleError as exc:
        raise HTTPException(exc.status, exc.message)


def installed_view(db: Session, user_id: int, pairs: list[tuple[UserApp, AppRow]]) -> list[s.InstalledApp]:
    ids = [a.id for _, a in pairs]
    ratings = rating_map(db, ids)
    states = {r.app_id: r.state for r, _ in pairs}
    grants: dict[str, list[str]] = {}
    if ids:
        for app_id, scope in db.execute(select(AppGrant.app_id, AppGrant.scope)
                                        .where(AppGrant.user_id == user_id, AppGrant.app_id.in_(ids))):
            grants.setdefault(app_id, []).append(scope)
    out = []
    for record, app in pairs:
        integrated = record.state == "enabled"
        adapter = registry.get(app.id) if integrated else None
        update_supported = adapter is not None and callable(getattr(adapter, "on_update", None))
        out.append(s.InstalledApp(
            app=to_app_out(app, ratings, states), state=record.state,
            installed_version=record.installed_version,
            update_available=integrated and update_supported and record.installed_version != app.version,
            favorite=record.favorite, position=record.position, last_opened_at=record.last_opened_at,
            granted_scopes=sorted(grants.get(app.id, []))))
    return out


def user_pairs(db: Session, user_id: int) -> list[tuple[UserApp, AppRow]]:
    rows = db.execute(select(UserApp, AppRow).join(AppRow, AppRow.id == UserApp.app_id)
                      .where(UserApp.user_id == user_id).order_by(UserApp.position, AppRow.name)).all()
    return [(r, a) for r, a in rows]


@router.get("", response_model=list[s.InstalledApp])
def my_apps(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return installed_view(db, user.id, user_pairs(db, user.id))


@router.get("/updates", response_model=list[s.InstalledApp])
def updates(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [i for i in installed_view(db, user.id, user_pairs(db, user.id)) if i.update_available]


@router.post("/{app_id}/install", response_model=s.InstalledApp, status_code=201)
def install(app_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    app = get_published_app(db, app_id)
    record, _ = _guard(lambda: lifecycle.install(db, user.id, app))
    db.commit()
    return installed_view(db, user.id, [(record, app)])[0]


@router.delete("/{app_id}", status_code=204)
def uninstall(app_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    app = db.get(AppRow, app_id)
    if app is None:
        raise HTTPException(404, "Application not found.")
    _guard(lambda: lifecycle.uninstall(db, user.id, app))
    db.commit()


@router.post("/{app_id}/launch", response_model=s.LaunchOut)
def launch(app_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    app = get_published_app(db, app_id)
    result = _guard(lambda: lifecycle.launch(db, user.id, app))
    db.commit()
    return s.LaunchOut(**result)


@router.post("/{app_id}/update", response_model=s.InstalledApp)
def update(app_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    app = get_published_app(db, app_id)
    record = _guard(lambda: lifecycle.apply_update(db, user.id, app))
    db.commit()
    return installed_view(db, user.id, [(record, app)])[0]


@router.put("/{app_id}/grants", response_model=list[str])
def set_grants(app_id: str, body: s.GrantsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Replace the scopes this user grants to one app. Only declared scopes are accepted."""
    app = get_published_app(db, app_id)
    if app.availability != Availability.INTEGRATED.value:
        raise HTTPException(409, "Permissions can only be granted to integrated applications.")
    if db.get(UserApp, (user.id, app_id)) is None:
        raise HTTPException(409, "Add the application to your workspace first.")
    requested = {x.strip().lower() for x in body.scopes}
    unknown = scope_rules.unknown_scopes(row_to_manifest(app), requested)
    if unknown:
        raise HTTPException(422, "Not requested by this application: " + ", ".join(sorted(unknown)))
    db.execute(delete(AppGrant).where(AppGrant.user_id == user.id, AppGrant.app_id == app_id))
    for scope in sorted(requested):
        db.add(AppGrant(user_id=user.id, app_id=app_id, scope=scope))
    db.commit()
    return sorted(requested)
