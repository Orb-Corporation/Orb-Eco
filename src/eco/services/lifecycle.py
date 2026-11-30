"""Application lifecycle: add to workspace, remove, launch, update.

Honesty rules enforced here:
- listed-only apps can never be installed;
- external apps are only *linked*; Eco does not install or detect them;
- integrated apps need a registered adapter, otherwise the install fails;
- installing never grants permissions (grants are a separate explicit step).
"""
from __future__ import annotations

from datetime import datetime, timezone
import logging

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from eco.core.manifest import Availability
from eco.integrations import registry
from eco.models import AppGrant, AppRow, UserApp
from eco.recommend.engine import ECO_API_VERSION


log = logging.getLogger("eco.lifecycle")


class LifecycleError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def install(db: Session, user_id: int, app: AppRow) -> tuple[UserApp, bool]:
    """Return (record, created). Idempotent."""
    existing = db.get(UserApp, (user_id, app.id))
    if existing:
        return existing, False
    if not app.published:
        raise LifecycleError(404, "Application not found.")
    if app.availability == Availability.LISTED_ONLY.value:
        raise LifecycleError(409, f"{app.name} is listed but not installable yet.")
    if app.min_eco_api > ECO_API_VERSION:
        raise LifecycleError(409, f"{app.name} requires a newer version of Eco.")
    missing = [d for d in app.dependencies if db.get(UserApp, (user_id, d)) is None]
    if missing:
        raise LifecycleError(409, "Add these required applications first: " + ", ".join(missing))

    integrated = app.availability == Availability.INTEGRATED.value
    if integrated:
        adapter = registry.get(app.id)
        if adapter is None:
            raise LifecycleError(409, f"No integration adapter is registered for {app.name}.")
        try:
            adapter.on_install(user_id)
        except Exception as exc:
            log.exception("Integration install failed for app %s", app.id)
            raise LifecycleError(502, f"{app.name} could not be installed. Check the integration service logs.") from exc

    position = (db.scalar(select(func.max(UserApp.position)).where(UserApp.user_id == user_id)) or 0) + 1
    record = UserApp(user_id=user_id, app_id=app.id, state="enabled" if integrated else "linked",
                     installed_version=app.version if integrated else None, position=position)
    db.add(record)
    db.flush()
    return record, True


def uninstall(db: Session, user_id: int, app: AppRow) -> None:
    record = db.get(UserApp, (user_id, app.id))
    if record is None:
        raise LifecycleError(404, "That application is not in your workspace.")
    installed = db.scalars(select(AppRow).join(UserApp, UserApp.app_id == AppRow.id)
                           .where(UserApp.user_id == user_id)).all()
    blocking = [a.name for a in installed if app.id in (a.dependencies or [])]
    if blocking:
        raise LifecycleError(409, "Remove these applications first: " + ", ".join(blocking))
    if record.state == "enabled":
        adapter = registry.get(app.id)
        if adapter is not None:
            try:
                adapter.on_uninstall(user_id)
            except Exception as exc:
                log.exception("Integration uninstall failed for app %s", app.id)
                raise LifecycleError(502, f"{app.name} could not be removed by its integration. Check service logs.") from exc
    db.execute(delete(AppGrant).where(AppGrant.user_id == user_id, AppGrant.app_id == app.id))
    db.delete(record)


def launch(db: Session, user_id: int, app: AppRow) -> dict:
    record = db.get(UserApp, (user_id, app.id))
    if record is None:
        raise LifecycleError(404, "Add this application to your workspace first.")
    if record.state == "linked":
        if not app.launch_url:
            raise LifecycleError(409, f"{app.name} has no launch address.")
        result = {"mode": "external", "url": app.launch_url}
    else:
        adapter = registry.get(app.id)
        if adapter is None:
            raise LifecycleError(501, f"{app.name} has no registered integration runtime.")
        try:
            route = adapter.launch_route(user_id)
        except Exception as exc:
            log.exception("Integration launch failed for app %s", app.id)
            raise LifecycleError(502, f"{app.name} could not be launched. Check the integration service logs.") from exc
        if (not isinstance(route, str) or not route.startswith("/")
                or route.startswith("//") or "\\" in route
                or any(ord(char) < 32 for char in route)):
            log.error("Integration adapter returned an invalid internal route for app %s", app.id)
            raise LifecycleError(502, f"{app.name} returned an invalid launch route.")
        result = {"mode": "integrated", "route": route}
    record.last_opened_at = datetime.now(timezone.utc)
    return result


def apply_update(db: Session, user_id: int, app: AppRow) -> UserApp:
    record = db.get(UserApp, (user_id, app.id))
    if record is None or record.state != "enabled":
        raise LifecycleError(409, "Only integrated applications in your workspace can be updated.")
    if record.installed_version == app.version:
        return record
    adapter = registry.get(app.id)
    updater = getattr(adapter, "on_update", None) if adapter is not None else None
    if not callable(updater):
        raise LifecycleError(501, f"{app.name} has no update handler. Its version was not changed.")
    try:
        updater(user_id, record.installed_version, app.version)
    except Exception as exc:
        log.exception("Integration update failed for app %s", app.id)
        raise LifecycleError(502, f"{app.name} could not be updated. Check the integration service logs.") from exc
    record.installed_version = app.version
    return record
