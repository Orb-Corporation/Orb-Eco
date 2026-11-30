"""Integration adapters: the contract between Eco Core and an integrated app.

An integrated application is only installable if an adapter for it is
registered here. No adapters ship in this release: the Orb repositories
(AEGIS, Spes, OrbOffice, Flow) have not been inspected from this environment,
so nothing pretends to integrate with them. To integrate an app, implement
IntegrationAdapter in its own module and call register() at startup.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from eco.core.manifest import SLUG_RE


@runtime_checkable
class IntegrationAdapter(Protocol):
    app_id: str

    def on_install(self, user_id: int) -> None:
        """Provision the app for a user. Raise to abort the install."""

    def on_uninstall(self, user_id: int) -> None:
        """Remove the app's data for a user, if the app stores any."""

    def launch_route(self, user_id: int) -> str:
        """Relative URL the web client opens to show the app."""

    def health(self) -> tuple[bool, str]:
        """(is_healthy, human-readable status)."""


@runtime_checkable
class UpdatableIntegrationAdapter(IntegrationAdapter, Protocol):
    """Optional extension for adapters that implement real version updates."""

    def on_update(self, user_id: int, old_version: str | None, new_version: str) -> None:
        """Upgrade one user's provisioned app from old_version to new_version."""


_adapters: dict[str, IntegrationAdapter] = {}


def register(adapter: IntegrationAdapter) -> None:
    if not isinstance(adapter, IntegrationAdapter):
        raise TypeError("adapter does not implement IntegrationAdapter")
    app_id = adapter.app_id
    if not isinstance(app_id, str) or not SLUG_RE.fullmatch(app_id):
        raise ValueError("adapter.app_id must be a lowercase application slug")
    existing = _adapters.get(app_id)
    if existing is not None and existing is not adapter:
        raise ValueError(f"an integration adapter is already registered for '{app_id}'")
    _adapters[app_id] = adapter


def get(app_id: str) -> IntegrationAdapter | None:
    return _adapters.get(app_id)


def all_adapters() -> list[IntegrationAdapter]:
    return list(_adapters.values())


def clear() -> None:  # used by tests
    _adapters.clear()
