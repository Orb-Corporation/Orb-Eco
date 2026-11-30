"""Application-specific permission scopes.

An Eco ID never grants an app anything by itself. A grant is an explicit
(user, app, scope) record created by the user, and an app can only be granted
scopes that its manifest declares.
"""
from __future__ import annotations

from eco.core.manifest import AppManifest


def grantable(manifest: AppManifest, requested: set[str]) -> set[str]:
    """Scopes from `requested` the manifest actually declares."""
    return requested & set(manifest.permissions)


def unknown_scopes(manifest: AppManifest, requested: set[str]) -> set[str]:
    return requested - set(manifest.permissions)


def is_allowed(granted: set[str], needed: str) -> bool:
    """Deny by default; only an exact granted scope allows access."""
    return needed in granted
