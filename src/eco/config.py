"""Environment-based configuration. Every value can be set as ECO_<NAME>."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ECO_",
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
    )

    environment: str = "development"  # development | test | production
    database_url: str = Field(
        default="sqlite:///./eco_dev.db",
        validation_alias=AliasChoices("ECO_DATABASE_URL", "DATABASE_URL"),
    )
    secure_cookies: bool = True
    base_url: str = "http://localhost:8000"
    catalog_dir: Path = ROOT / "catalog"
    web_dir: Path = ROOT / "web"

    # SMTP is used for account verification and password recovery.
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_use_ssl: bool = False  # implicit TLS (typically port 465); otherwise STARTTLS (typically 587)
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@localhost"

    @field_validator("smtp_host", "smtp_user", "smtp_password")
    @classmethod
    def normalize_optional_smtp_values(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def validate_smtp_credentials(self):
        if bool(self.smtp_user) != bool(self.smtp_password):
            raise ValueError("ECO_SMTP_USER and ECO_SMTP_PASSWORD must be configured together.")
        if self.smtp_use_ssl and self.smtp_port == 587:
            raise ValueError("ECO_SMTP_USE_SSL is intended for implicit-TLS SMTP ports such as 465, not 587.")
        return self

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
            parsed.port  # Accessing port validates its numeric range.
        except ValueError as exc:
            raise ValueError("ECO_BASE_URL must be a valid http(s) URL.") from exc

        if (
            parsed.scheme.lower() not in {"http", "https"}
            or not hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "ECO_BASE_URL must be an http(s) URL without credentials, query or fragment."
            )
        return value.rstrip("/")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_url(cls, value: str) -> str:
        # Render commonly supplies postgres:// or postgresql:// URLs.
        if isinstance(value, str) and value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://"):]
        if isinstance(value, str) and value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
