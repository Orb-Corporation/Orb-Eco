import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from eco.core.manifest import AppManifest
from eco.api.common import can_install, to_app_out
from eco.db import Base, make_engine
from eco.models import AppRow, User, UserApp
from eco.services.catalog import sync_catalog, upsert_manifest


def manifest(app_id: str, source: str = "orb_official") -> AppManifest:
    availability = "external" if source == "external" else "listed_only"
    values = {
        "id": app_id,
        "name": app_id.replace("-", " ").title(),
        "version": "1.0",
        "source": source,
        "availability": availability,
        "summary": "Catalog test app",
        "publisher": "Orb",
    }
    if availability == "external":
        values["launch_url"] = "https://example.org/"
    return AppManifest.from_dict(values)


@pytest.fixture
def db():
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        yield session
    engine.dispose()


def test_sync_removes_stale_catalog_rows_without_workspace_members(db):
    kept = manifest("kept-app")
    stale = manifest("stale-app", source="external")
    assert sync_catalog(db, [kept, stale]) == 2
    assert db.get(AppRow, "stale-app") is not None

    assert sync_catalog(db, [kept]) == 1
    assert db.get(AppRow, "kept-app").published is True
    assert db.get(AppRow, "stale-app") is None


def test_sync_unpublishes_stale_apps_with_existing_workspace_members(db):
    stale = manifest("retired-app", source="external")
    sync_catalog(db, [stale])
    user = User(
        username="cataloguser",
        email="cataloguser@example.org",
        display_name="Catalog User",
        password_hash="test-only",
    )
    db.add(user)
    db.flush()
    db.add(UserApp(user_id=user.id, app_id="retired-app", state="linked"))
    db.commit()

    sync_catalog(db, [])

    row = db.get(AppRow, "retired-app")
    membership = db.get(UserApp, (user.id, "retired-app"))
    assert row is not None and row.published is False
    assert can_install(row) is False
    assert to_app_out(row).published is False
    assert membership is not None


def test_sync_does_not_delete_reviewed_community_apps(db):
    community = manifest("community-app", source="community")
    upsert_manifest(db, community, published=True)
    db.commit()

    sync_catalog(db, [manifest("official-app")])

    row = db.get(AppRow, "community-app")
    assert row is not None and row.published is True
    assert row.source == "community"
