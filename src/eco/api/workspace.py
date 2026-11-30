"""Workspace: favourites, ordering, recents, preferences and integration status."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from eco.api import schemas as s
from eco.api.apps import installed_view, user_pairs
from eco.api.deps import current_user
from eco.db import get_db
from eco.integrations import registry
from eco.models import AppRow, User, UserApp, WorkspacePref
from eco.core.manifest import Availability

log = logging.getLogger("eco.workspace")
router = APIRouter(prefix="/api/workspace", tags=["workspace"])


def _prefs(db: Session, user_id: int) -> WorkspacePref:
    prefs = db.get(WorkspacePref, user_id)
    if prefs is None:
        prefs = WorkspacePref(user_id=user_id)
        db.add(prefs)
        db.flush()
    return prefs


def integration_status(db: Session) -> list[dict]:
    """Honest status per integrated catalog entry: is an adapter actually registered?"""
    rows = db.scalars(select(AppRow).where(AppRow.published.is_(True),
                                           AppRow.availability.in_([Availability.INTEGRATED.value,
                                                                    Availability.LISTED_ONLY.value]),
                                           AppRow.source == "orb_official")).all()
    status = []
    for row in rows:
        # A listed-only catalog entry is not an integration, even if an adapter
        # was accidentally registered before its manifest was reviewed.
        adapter = registry.get(row.id) if row.availability == Availability.INTEGRATED.value else None
        if adapter is not None:
            try:
                result = adapter.health()
                if (not isinstance(result, tuple) or len(result) != 2
                        or not isinstance(result[0], bool) or not isinstance(result[1], str)):
                    raise ValueError("Adapter health response must be (bool, str).")
                healthy, detail = result
                status.append({"app_id": row.id, "name": row.name,
                               "state": "connected" if healthy else "unhealthy",
                               "detail": detail[:256]})
            except Exception:
                log.exception("Integration health check failed for app %s", row.id)
                status.append({"app_id": row.id, "name": row.name, "state": "unhealthy",
                               "detail": "Health check failed. Check the integration service logs."})
        else:
            status.append({"app_id": row.id, "name": row.name, "state": "not_connected",
                           "detail": "No integration adapter is registered."})
    return status


@router.get("", response_model=s.WorkspaceOut)
def workspace(user: User = Depends(current_user), db: Session = Depends(get_db)):
    pairs = user_pairs(db, user.id)
    apps = installed_view(db, user.id, pairs)
    recent = sorted((r for r, _ in pairs if r.last_opened_at), key=lambda r: r.last_opened_at, reverse=True)[:6]
    prefs = _prefs(db, user.id)
    db.commit()
    return s.WorkspaceOut(apps=apps, favorites=[a.app.id for a in apps if a.favorite],
                          recent=[r.app_id for r in recent],
                          preferences=s.PrefsIO(theme=prefs.theme, layout=prefs.layout),
                          integrations=integration_status(db))


def _record(db: Session, user_id: int, app_id: str) -> UserApp:
    record = db.get(UserApp, (user_id, app_id))
    if record is None:
        raise HTTPException(404, "That application is not in your workspace.")
    return record


@router.put("/favorites/{app_id}", status_code=204)
def favorite(app_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _record(db, user.id, app_id).favorite = True
    db.commit()


@router.delete("/favorites/{app_id}", status_code=204)
def unfavorite(app_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _record(db, user.id, app_id).favorite = False
    db.commit()


@router.put("/order", status_code=204)
def reorder(body: s.OrderIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    records = {r.app_id: r for r in db.scalars(select(UserApp).where(UserApp.user_id == user.id))}
    if set(body.app_ids) - set(records):
        raise HTTPException(422, "The order contains applications that are not in your workspace.")
    for index, app_id in enumerate(body.app_ids):
        records[app_id].position = index
    rest = sorted((r for a, r in records.items() if a not in body.app_ids), key=lambda r: r.position)
    for offset, record in enumerate(rest, start=len(body.app_ids)):
        record.position = offset
    db.commit()


@router.get("/preferences", response_model=s.PrefsIO)
def get_prefs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    prefs = _prefs(db, user.id)
    db.commit()
    return s.PrefsIO(theme=prefs.theme, layout=prefs.layout)


@router.put("/preferences", response_model=s.PrefsIO)
def set_prefs(body: s.PrefsIO, user: User = Depends(current_user), db: Session = Depends(get_db)):
    prefs = _prefs(db, user.id)
    prefs.theme, prefs.layout = body.theme, body.layout
    db.commit()
    return body
