"""Environment-based configuration. Every value can be set as ECO_<NAME>."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ECO_", env_file=".env", extra="ignore", populate_by_name=True)

    environment: str = "development"            # development | production
    database_url: str = Field(default="sqlite:///./eco_dev.db", validation_alias=AliasChoices("ECO_DATABASE_URL", "DATABASE_URL"))  # PostgreSQL in production
    secure_cookies: bool = True                 # must be true behind HTTPS
    base_url: str = "http://localhost:8000"      # used in recovery links
    catalog_dir: Path = ROOT / "catalog"
    web_dir: Path = ROOT / "web"

    # Optional SMTP for password recovery mail. Eco ID is not an email provider.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@localhost"

    @field_validator("environment")
    @classmethod
    def normalize_environment(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"development", "test", "production"}:
            raise ValueError("ECO_ENVIRONMENT must be development, test or production.")
        return value

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        value = value.strip()
        try:
            parsed = urlsplit(value)
            hostname = parsed.hostname
            parsed.port
        except ValueError as exc:
            raise ValueError("ECO_BASE_URL must be a valid http(s) URL.") from exc
        if (parsed.scheme.lower() not in {"http", "https"} or not hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment):
            raise ValueError("ECO_BASE_URL must be an http(s) URL without credentials, query or fragment.")
        return value.rstrip("/")

    @field_validator("environment")
    @classmethod
    def normalize_environment(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"development", "test", "production"}:
            raise ValueError("ECO_ENVIRONMENT must be development, test or production.")
        return value

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        try:
            parsed = urlsplit(value)
            hostname = parsed.hostname
            parsed.port
        except ValueError as exc:
            raise ValueError("ECO_BASE_URL must be a valid http(s) URL.") from exc
        if (parsed.scheme.lower() not in {"http", "https"} or not hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment):
            raise ValueError("ECO_BASE_URL must be a valid http(s) URL without embedded credentials.")
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_url(cls, value: str) -> str:
        # Render and other hosts often expose PostgreSQL URLs without a driver suffix.
        if isinstance(value, str) and value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://"):]
        if isinstance(value, str) and value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
