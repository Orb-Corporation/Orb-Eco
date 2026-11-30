"""Environment-based configuration. Every value can be set as ECO_<NAME>."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ECO_", env_file=".env", extra="ignore")

    environment: str = "development"            # development | production
    database_url: str = "sqlite:///./eco_dev.db"  # PostgreSQL in production
    secure_cookies: bool = False                 # must be true behind HTTPS
    base_url: str = "http://localhost:8000"      # used in recovery links
    catalog_dir: Path = ROOT / "catalog"
    web_dir: Path = ROOT / "web"

    # Optional SMTP for password recovery mail. Eco ID is not an email provider.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@localhost"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
