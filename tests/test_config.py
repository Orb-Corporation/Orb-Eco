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


def test_environment_is_normalized_and_restricted():
    assert Settings(_env_file=None, environment=" Production ").is_production
    import pytest
    with pytest.raises(ValueError):
        Settings(_env_file=None, environment="prod")


def test_base_url_must_be_a_valid_http_url_without_credentials():
    import pytest
    with pytest.raises(ValueError):
        Settings(_env_file=None, base_url="https:///missing-host")
    with pytest.raises(ValueError):
        Settings(_env_file=None, base_url="https://user:pass@example.org")
    with pytest.raises(ValueError):
        Settings(_env_file=None, base_url="https://example.org/#fragment")


def test_production_startup_rejects_ephemeral_sqlite():
    import pytest
    from eco.main import validate_production_settings

    settings = Settings(
        _env_file=None,
        environment="production",
        base_url="https://eco.example.org",
        database_url="sqlite:///./eco.db",
        secure_cookies=True,
    )
    with pytest.raises(RuntimeError, match="requires PostgreSQL"):
        validate_production_settings(settings)


def test_production_startup_accepts_secure_postgres_configuration():
    from eco.main import validate_production_settings

    settings = Settings(
        _env_file=None,
        environment="production",
        base_url="https://eco.example.org",
        database_url="postgresql+psycopg://eco:secret@db.example/eco",
        secure_cookies=True,
    )
    assert validate_production_settings(settings) is None


def test_production_startup_rejects_insecure_cookie_setting():
    import pytest
    from eco.main import validate_production_settings

    settings = Settings(
        _env_file=None,
        environment="production",
        base_url="https://eco.example.org",
        database_url="postgresql+psycopg://eco:secret@db.example/eco",
        secure_cookies=False,
    )
    with pytest.raises(RuntimeError, match="SECURE_COOKIES"):
        validate_production_settings(settings)
