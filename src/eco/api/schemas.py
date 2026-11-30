"""Request and response models. These drive the generated API documentation."""
from __future__ import annotations

import re
from urllib.parse import urlsplit
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[a-z0-9_]{3,32}$")


def _email(v: str) -> str:
    v = v.strip().lower()
    if len(v) > 254 or not EMAIL_RE.match(v):
        raise ValueError("Enter a valid email address.")
    return v

    
def _display_name(v: str | None) -> str | None:
    if v is None:
        return None
    v = " ".join(v.split())
    if not v:
        raise ValueError("Display name cannot be empty.")
    return v


class RegisterIn(BaseModel):
    username: str
    email: str
    password: str = Field(min_length=10, max_length=256)
    display_name: str | None = Field(default=None, max_length=64)

    @field_validator("username")
    @classmethod
    def _u(cls, v: str) -> str:
        v = v.strip().lower()
        if not USERNAME_RE.match(v):
            raise ValueError("Username must be 3-32 characters: letters, digits or underscore.")
        return v

    @field_validator("email")
    @classmethod
    def _e(cls, v: str) -> str:
        return _email(v)

    @field_validator("display_name")
    @classmethod
    def _dn(cls, v):
        return _display_name(v)


class LoginIn(BaseModel):
    identifier: str = Field(min_length=1, max_length=254, description="Username or email")
    password: str = Field(min_length=1, max_length=256)


class ProfileIn(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("display_name")
    @classmethod
    def _dn(cls, v):
        return _display_name(v)

class EmailChangeIn(BaseModel):
    email: str
    current_password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _e(cls, v: str) -> str:
        return _email(v)


class EmailVerificationConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(min_length=10, max_length=256)


class RecoveryRequestIn(BaseModel):
    identifier: str = Field(min_length=1, max_length=254)


class RecoveryConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=10, max_length=256)


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=256)


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    email_verified: bool
    pending_email: str | None = None
    display_name: str
    is_admin: bool
    created_at: datetime


class AuthOut(BaseModel):
    token: str | None = Field(description="Bearer token for non-browser clients; omitted for browser-cookie sessions.")
    user: UserOut


class SessionOut(BaseModel):
    id: int
    created_at: datetime
    last_seen_at: datetime
    user_agent: str | None
    current: bool


class SessionsRevokedOut(BaseModel):
    revoked: int


class AppOut(BaseModel):
    id: str
    name: str
    version: str
    source: Literal["orb_official", "community", "external"]
    availability: Literal["integrated", "external", "listed_only"]
    summary: str
    publisher: str
    categories: list[str]
    audiences: list[str]
    capabilities: list[str]
    permissions: list[str]
    dependencies: list[str]
    min_eco_api: int
    repository_url: str | None
    website_url: str | None
    launch_url: str | None
    verified: bool
    published: bool
    can_install: bool = Field(description="False for listed-only or incompatible apps.")
    rating_average: float | None = None
    rating_count: int = 0
    user_state: Literal["enabled", "linked"] | None = None


class AppPage(BaseModel):
    items: list[AppOut]
    total: int


class Facets(BaseModel):
    categories: dict[str, int]
    audiences: dict[str, int]
    capabilities: dict[str, int]
    sources: dict[str, int]
    availability: dict[str, int]


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    body: str = Field(default="", max_length=2000)


class ReviewOut(BaseModel):
    id: int
    username: str
    rating: int
    body: str
    created_at: datetime


class InstalledApp(BaseModel):
    app: AppOut
    state: Literal["enabled", "linked"]
    installed_version: str | None
    update_available: bool
    favorite: bool
    position: int
    last_opened_at: datetime | None
    granted_scopes: list[str]


class GrantsIn(BaseModel):
    scopes: list[str] = Field(max_length=50)


class LaunchOut(BaseModel):
    mode: Literal["external", "integrated"]
    url: str | None = None
    route: str | None = None


class OrderIn(BaseModel):
    app_ids: list[str] = Field(max_length=500)

    @field_validator("app_ids")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        if len(v) != len(set(v)):
            raise ValueError("Application order cannot contain duplicates.")
        return v


class PrefsIO(BaseModel):
    theme: Literal["system", "light", "dark"] = "system"
    layout: Literal["grid", "list"] = "grid"


class WorkspaceOut(BaseModel):
    apps: list[InstalledApp]
    favorites: list[str]
    recent: list[str]
    preferences: PrefsIO
    integrations: list[dict]


class RecommendIn(BaseModel):
    audience: str = Field(min_length=1, max_length=64)
    needs: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("audience")
    @classmethod
    def _audience(cls, value: str) -> str:
        value = value.strip().lower()
        if not value:
            raise ValueError("Audience cannot be empty.")
        return value

    @field_validator("needs")
    @classmethod
    def _needs(cls, values: list[str]) -> list[str]:
        normalized = []
        for value in values:
            value = value.strip().lower()
            if not value:
                raise ValueError("Needs cannot contain empty values.")
            if len(value) > 64:
                raise ValueError("Each need must be at most 64 characters.")
            if value not in normalized:
                normalized.append(value)
        return normalized


class RecommendedItem(BaseModel):
    app: AppOut
    score: int
    reasons: list[str]
    required_by: list[str]
    actionable: bool


class RecommendOut(BaseModel):
    audience: str
    needs: list[str]
    items: list[RecommendedItem]
    unresolved_dependencies: dict[str, list[str]]
    skipped_incompatible: list[str]


class ApplyIn(BaseModel):
    approved: bool = Field(description="Must be true: nothing is added without explicit approval.")
    app_ids: list[str] = Field(min_length=1, max_length=50)


class ApplyResult(BaseModel):
    app_id: str
    status: Literal["added", "already_added", "skipped"]
    detail: str


class SubmissionIn(BaseModel):
    manifest: dict


class SubmissionOut(BaseModel):
    id: int
    app_id: str
    status: str
    note: str
    created_at: datetime


class SubmissionReviewIn(BaseModel):
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=2000)


class InfraIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    endpoint: str = Field(max_length=500)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Name cannot be empty.")
        return v

    @field_validator("endpoint")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        try:
            parsed = urlsplit(v)
            hostname = parsed.hostname
            parsed.port
        except ValueError as exc:
            raise ValueError("Endpoint must be a valid https:// URL.") from exc
        if (parsed.scheme.lower() != "https" or not hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment):
            raise ValueError("Endpoint must be a valid https:// URL without embedded credentials.")
        return v


class InfraOut(BaseModel):
    id: int
    name: str
    kind: str
    endpoint: str
    created_at: datetime


class AdminSubmissionOut(BaseModel):
    id: int
    app_id: str
    status: str
    note: str
    created_at: datetime
    submitted_by: str
    manifest: dict
