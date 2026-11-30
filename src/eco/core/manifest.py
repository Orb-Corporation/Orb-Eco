"""Application manifest: the contract every Eco application listing must satisfy.

A manifest describes an application. It never records installation state;
installation state is per-user and must come from a real install/detect step.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit
from dataclasses import dataclass
from enum import Enum

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
SCOPE_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")  # e.g. files.read


class Source(str, Enum):
    ORB_OFFICIAL = "orb_official"
    COMMUNITY = "community"
    EXTERNAL = "external"


class Availability(str, Enum):
    INTEGRATED = "integrated"        # talks to Eco Core through the app API
    EXTERNAL_LAUNCH = "external"     # launched from Eco, runs independently
    LISTED_ONLY = "listed_only"      # shown in the catalog, not installable yet


class ManifestError(ValueError):
    """Raised when a manifest is invalid. The message lists every problem."""


@dataclass(frozen=True)
class AppManifest:
    id: str
    name: str
    version: str
    source: Source
    availability: Availability
    summary: str
    publisher: str
    categories: tuple[str, ...] = ()
    audiences: tuple[str, ...] = ()       # usage categories, e.g. "education"
    capabilities: tuple[str, ...] = ()    # needs it covers, e.g. "documents"
    permissions: tuple[str, ...] = ()     # scopes the app asks for
    dependencies: tuple[str, ...] = ()    # other manifest ids
    min_eco_api: int = 1
    repository_url: str | None = None
    website_url: str | None = None
    launch_url: str | None = None         # external apps: how to launch
    verified: bool = False                # set only by a review process

    @staticmethod
    def from_dict(data: dict) -> "AppManifest":
        errors: list[str] = []
        if not isinstance(data, dict):
            raise ManifestError("manifest must be a JSON object")

        def text(key: str, required: bool = True, max_length: int | None = None) -> str | None:
            value = data.get(key)
            if value is None:
                if required:
                    errors.append(f"'{key}' is required")
                return None
            if not isinstance(value, str):
                errors.append(f"'{key}' must be a string")
                return None
            value = value.strip()
            if not value:
                if required:
                    errors.append(f"'{key}' is required and cannot be blank")
                return None
            if max_length is not None and len(value) > max_length:
                errors.append(f"'{key}' must be at most {max_length} characters")
                return None
            return value

        def strings(key: str) -> tuple[str, ...]:
            value = data.get(key, [])
            if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) for v in value):
                errors.append(f"'{key}' must be a list of strings")
                return ()
            if len(value) > 50:
                errors.append(f"'{key}' cannot contain more than 50 entries")
            cleaned = []
            for item in value[:50]:
                item = item.strip().lower()
                if not item:
                    errors.append(f"'{key}' cannot contain blank entries")
                elif len(item) > 64:
                    errors.append(f"entries in '{key}' must be at most 64 characters")
                else:
                    cleaned.append(item)
            return tuple(dict.fromkeys(cleaned))

        app_id = text("id", max_length=63)
        if app_id and not SLUG_RE.match(app_id):
            errors.append("'id' must be a lowercase slug (letters, digits, hyphens)")

        try:
            source = Source(data.get("source"))
        except (TypeError, ValueError):
            errors.append(f"'source' must be one of {[s.value for s in Source]}")
            source = Source.COMMUNITY
        try:
            availability = Availability(data.get("availability"))
        except (TypeError, ValueError):
            errors.append(f"'availability' must be one of {[a.value for a in Availability]}")
            availability = Availability.LISTED_ONLY

        permissions = strings("permissions")
        for scope in permissions:
            if not SCOPE_RE.match(scope):
                errors.append(f"permission '{scope}' is not a valid scope (e.g. 'files.read')")

        dependencies = strings("dependencies")
        for dep_id in dependencies:
            if not SLUG_RE.match(dep_id):
                errors.append(f"dependency '{dep_id}' must be a lowercase slug")
        if app_id and app_id in dependencies:
            errors.append("an application cannot depend on itself")

        urls = {k: text(k, required=False, max_length=500)
                for k in ("repository_url", "website_url", "launch_url")}
        for key, url in urls.items():
            if url:
                try:
                    parsed = urlsplit(url)
                    hostname = parsed.hostname
                    parsed.port  # Accessing port validates its numeric range.
                except (TypeError, ValueError):
                    errors.append(f"'{key}' must be a valid http(s) URL")
                    continue
                if (parsed.scheme.lower() not in ("https", "http") or not hostname
                        or parsed.username is not None or parsed.password is not None):
                    errors.append(f"'{key}' must be a valid http(s) URL without embedded credentials")
        if availability is Availability.EXTERNAL_LAUNCH and not urls["launch_url"]:
            errors.append("external applications need 'launch_url'")

        verified = data.get("verified", False)
        if not isinstance(verified, bool):
            errors.append("'verified' must be a boolean")
        if verified is True and source is Source.COMMUNITY:
            errors.append("community submissions cannot set 'verified' themselves")

        min_api = data.get("min_eco_api", 1)
        if not isinstance(min_api, int) or isinstance(min_api, bool) or min_api < 1:
            errors.append("'min_eco_api' must be a positive integer")
            min_api = 1

        name, version = text("name", max_length=100), text("version", max_length=40)
        summary, publisher = text("summary", max_length=5000), text("publisher", max_length=100)
        categories = strings("categories")
        audiences = strings("audiences")
        capabilities = strings("capabilities")
        if errors:
            raise ManifestError("; ".join(errors))

        return AppManifest(
            id=app_id, name=name, version=version, source=source,
            availability=availability, summary=summary, publisher=publisher,
            categories=categories, audiences=audiences,
            capabilities=capabilities, permissions=permissions,
            dependencies=dependencies, min_eco_api=min_api,
            repository_url=urls["repository_url"], website_url=urls["website_url"],
            launch_url=urls["launch_url"], verified=verified,
        )

    def to_dict(self) -> dict:
        """Return only canonical, validated manifest fields."""
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "source": self.source.value,
            "availability": self.availability.value,
            "summary": self.summary,
            "publisher": self.publisher,
            "categories": list(self.categories),
            "audiences": list(self.audiences),
            "capabilities": list(self.capabilities),
            "permissions": list(self.permissions),
            "dependencies": list(self.dependencies),
            "min_eco_api": self.min_eco_api,
            "repository_url": self.repository_url,
            "website_url": self.website_url,
            "launch_url": self.launch_url,
            "verified": self.verified,
        }
