"""API test fixtures. These need FastAPI, SQLAlchemy and httpx; without them the
whole directory is skipped (see README: API tests are pending execution)."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

PASSWORD = "correct horse battery"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ECO_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("ECO_ENVIRONMENT", "test")
    monkeypatch.setenv("ECO_SECURE_COOKIES", "false")
    from eco.config import get_settings
    from eco.db import Base, get_engine, get_sessionmaker
    from eco.integrations import registry
    from eco.api import auth
    for cached in (get_settings, get_engine, get_sessionmaker):
        cached.cache_clear()
    registry.clear()
    for limiter in (auth.limiter, auth.registration_limiter, auth.recovery_limiter,
                    auth.confirmation_limiter):
        limiter._failures.clear()
    from eco import models  # noqa: F401
    Base.metadata.create_all(get_engine())
    from eco.main import create_app
    with TestClient(create_app(), headers={"X-Eco-Client": "test"}) as c:
        yield c
    for cached in (get_settings, get_engine, get_sessionmaker):
        cached.cache_clear()


@pytest.fixture
def make_user(client):
    def _make(username="ada", email=None):
        r = client.post("/api/auth/register", json={
            "username": username, "email": email or f"{username}@example.org", "password": PASSWORD})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def user(client, make_user):
    return make_user()
