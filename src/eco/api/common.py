"""Helpers shared by the catalog, store, workspace and recommendation routers."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from eco.api import schemas as s
from eco.core.manifest import Availability
from eco.models import AppRow, Review, UserApp
from eco.integrations import registry
from eco.recommend.engine import ECO_API_VERSION


def can_install(a: AppRow) -> bool:
    if not a.published or a.availability == Availability.LISTED_ONLY.value or a.min_eco_api > ECO_API_VERSION:
        return False
    if a.availability == Availability.INTEGRATED.value and registry.get(a.id) is None:
        return False
    return True


def to_app_out(a: AppRow, ratings: dict[str, tuple[float, int]] | None = None,
               states: dict[str, str] | None = None) -> s.AppOut:
    avg, count = (ratings or {}).get(a.id, (None, 0))
    return s.AppOut(
        id=a.id, name=a.name, version=a.version, source=a.source, availability=a.availability,
        summary=a.summary, publisher=a.publisher, categories=a.categories or [],
        audiences=a.audiences or [], capabilities=a.capabilities or [],
        permissions=a.permissions or [], dependencies=a.dependencies or [],
        min_eco_api=a.min_eco_api, repository_url=a.repository_url, website_url=a.website_url,
        launch_url=a.launch_url, verified=a.verified, published=a.published, can_install=can_install(a),
        rating_average=round(avg, 2) if avg is not None else None, rating_count=count,
        user_state=(states or {}).get(a.id))


def rating_map(db: Session, ids: list[str]) -> dict[str, tuple[float, int]]:
    if not ids:
        return {}
    rows = db.execute(select(Review.app_id, func.avg(Review.rating), func.count(Review.id))
                      .where(Review.app_id.in_(ids)).group_by(Review.app_id)).all()
    return {app_id: (float(avg), int(n)) for app_id, avg, n in rows}


def state_map(db: Session, user_id: int | None, ids: list[str]) -> dict[str, str]:
    if user_id is None or not ids:
        return {}
    rows = db.execute(select(UserApp.app_id, UserApp.state)
                      .where(UserApp.user_id == user_id, UserApp.app_id.in_(ids))).all()
    return dict(rows)


def get_published_app(db: Session, app_id: str) -> AppRow:
    app = db.get(AppRow, app_id)
    if app is None or not app.published:
        raise HTTPException(404, "Application not found.")
    return app
