"""Integration adapters: the contract between Eco Core and an integrated app.

An integrated application is only installable if an adapter for it is
registered here. No adapters ship in this release: the Orb repositories
(AEGIS, Spes, OrbOffice, Flow) have not been inspected from this environment,
so nothing pretends to integrate with them. To integrate an app, implement
IntegrationAdapter in its own module and call register() at startup.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable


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
    _adapters[adapter.app_id] = adapter


def get(app_id: str) -> IntegrationAdapter | None:
    return _adapters.get(app_id)


def all_adapters() -> list[IntegrationAdapter]:
    return list(_adapters.values())


def clear() -> None:  # used by tests
    _adapters.clear()
