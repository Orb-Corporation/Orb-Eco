from eco.config import Settings


def test_postgres_urls_are_normalized_for_psycopg():
    legacy = Settings(_env_file=None, database_url="postgres://eco:secret@db.example/eco")
    standard = Settings(_env_file=None, database_url="postgresql://eco:secret@db.example/eco")
    explicit = Settings(_env_file=None, database_url="postgresql+psycopg://eco:secret@db.example/eco")
    assert legacy.database_url == "postgresql+psycopg://eco:secret@db.example/eco"
    assert standard.database_url == "postgresql+psycopg://eco:secret@db.example/eco"
    assert explicit.database_url == "postgresql+psycopg://eco:secret@db.example/eco"


def test_hosted_cookie_default_is_secure():
    settings = Settings(_env_file=None)
    assert settings.secure_cookies is True


def test_database_url_can_come_from_platform_environment(monkeypatch):
    monkeypatch.delenv("ECO_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://eco:secret@db.example/eco")
    settings = Settings(_env_file=None)
    assert settings.database_url.startswith("postgresql+psycopg://")
