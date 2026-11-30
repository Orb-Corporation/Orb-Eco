def test_recommend_uses_real_metadata(client):
    r = client.post("/api/surprise/recommend", json={"audience": "education", "needs": ["documents"]}).json()
    assert [i["app"]["id"] for i in r["items"]] == ["libreoffice", "orboffice"]
    assert client.post("/api/surprise/recommend", json={"audience": "manufacturing"}).json()["items"] == []


def test_recommendation_inputs_are_normalized_and_bounded(client):
    response = client.post("/api/surprise/recommend", json={
        "audience": " EDUCATION ",
        "needs": [" Documents ", "documents"],
    })
    assert response.status_code == 200
    assert response.json()["audience"] == "education"
    assert response.json()["needs"] == ["documents"]

    assert client.post("/api/surprise/recommend", json={
        "audience": "   ", "needs": []
    }).status_code == 422
    assert client.post("/api/surprise/recommend", json={
        "audience": "education", "needs": ["x" * 65]
    }).status_code == 422
    assert client.post("/api/surprise/recommend", json={
        "audience": "education", "needs": ["   "]
    }).status_code == 422


def test_apply_requires_approval_and_sign_in(client, user):
    assert client.post("/api/surprise/apply", json={"approved": False, "app_ids": ["libreoffice"]}).status_code == 422
    r = client.post("/api/surprise/apply", json={"approved": True, "app_ids": ["libreoffice", "orboffice", "ghost"]})
    by_id = {x["app_id"]: x["status"] for x in r.json()}
    assert by_id == {"libreoffice": "added", "orboffice": "added", "ghost": "skipped"}
    assert client.get("/api/apps").json()[0]["granted_scopes"] == []     # no permissions granted


def test_apply_anonymous_rejected(client):
    assert client.post("/api/surprise/apply", json={"approved": True, "app_ids": ["libreoffice"]}).status_code == 401


def test_workspace_favorites_order_prefs_and_honest_integrations(client, user):
    client.post("/api/apps/libreoffice/install")
    assert client.put("/api/workspace/favorites/libreoffice").status_code == 204
    assert client.put("/api/workspace/favorites/aegis").status_code == 404
    assert client.put("/api/workspace/order", json={"app_ids": ["aegis"]}).status_code == 422
    client.post("/api/apps/libreoffice/launch")
    ws = client.get("/api/workspace").json()
    assert ws["favorites"] == ["libreoffice"] and ws["recent"] == ["libreoffice"]
    assert {i["state"] for i in ws["integrations"]} == {"not_connected"}
    assert client.put("/api/workspace/preferences", json={"theme": "dark", "layout": "list"}).status_code == 200
    assert client.get("/api/workspace/preferences").json() == {"theme": "dark", "layout": "list"}


def test_infra_targets_need_https_and_are_private(client, user, make_user):
    assert client.post("/api/infra/targets", json={"name": "x", "endpoint": "http://insecure"}).status_code == 422
    assert client.post("/api/infra/targets", json={"name": "x", "endpoint": "https://[::1"}).status_code == 422
    assert client.post("/api/infra/targets", json={"name": "x", "endpoint": "https://example.org:99999"}).status_code == 422
    assert client.post("/api/infra/targets", json={"name": "x", "endpoint": "https://example.org/?token=secret"}).status_code == 422
    assert client.post("/api/infra/targets", json={"name": "x", "endpoint": "https://example.org/#admin"}).status_code == 422
    t = client.post("/api/infra/targets", json={"name": "home", "endpoint": "https://eco.example.org"}).json()
    client.post("/api/auth/logout")
    make_user("grace")
    assert client.get("/api/infra/targets").json() == []
    assert client.request("DELETE", f"/api/infra/targets/{t['id']}").status_code == 404


def test_submission_queue_has_size_and_pending_count_limits(client, user):
    oversized = {
        "manifest": {
            "id": "large-app", "name": "Large App", "version": "1.0",
            "availability": "external", "summary": "s", "publisher": "Ada",
            "launch_url": "https://example.org/", "extra": "x" * (65 * 1024)
        }
    }
    assert client.post("/api/submissions", json=oversized).status_code == 413

    for index in range(5):
        manifest = {
            "id": f"pending-{index}", "name": f"Pending {index}", "version": "1.0",
            "availability": "external", "summary": "s", "publisher": "Ada",
            "launch_url": "https://example.org/"
        }
        assert client.post("/api/submissions", json={"manifest": manifest}).status_code == 201
    sixth = {
        "id": "pending-sixth", "name": "Pending sixth", "version": "1.0",
        "availability": "external", "summary": "s", "publisher": "Ada",
        "launch_url": "https://example.org/"
    }
    assert client.post("/api/submissions", json={"manifest": sixth}).status_code == 429


def test_submission_review_flow(client, user, make_user):
    manifest = dict(id="my-tool", name="My Tool", version="1.0", availability="external", summary="s",
                    publisher="Ada", launch_url="https://example.org/", verified=True,
                    unexpected_internal_flag=True)
    r = client.post("/api/submissions", json={"manifest": manifest})
    assert r.status_code == 201                      # 'verified' is forced to False, never self-declared
    assert client.get("/api/store/apps/my-tool").status_code == 404   # not published yet
    assert client.get("/api/admin/submissions").status_code == 403
    assert client.post(f"/api/admin/submissions/{r.json()['id']}/review", json={"decision": "approve"}).status_code == 403
    from eco.db import get_sessionmaker
    from eco.models import User
    from sqlalchemy import select
    with get_sessionmaker()() as db:
        db.scalar(select(User).where(User.username == "ada")).is_admin = True
        db.commit()
    queue = client.get("/api/admin/submissions")
    assert queue.status_code == 200
    assert queue.json()[0]["manifest"]["name"] == "My Tool"
    assert "unexpected_internal_flag" not in queue.json()[0]["manifest"]
    assert queue.json()[0]["manifest"]["verified"] is False
    assert queue.json()[0]["submitted_by"] == "ada"
    ok = client.post(f"/api/admin/submissions/{r.json()['id']}/review", json={"decision": "approve"})
    assert ok.status_code == 200
    detail = client.get("/api/store/apps/my-tool").json()
    assert detail["source"] == "community" and detail["verified"] is False
    assert client.get("/api/admin/submissions").json() == []
    assert client.post(f"/api/admin/submissions/{r.json()['id']}/review", json={"decision": "reject"}).status_code == 404


def _community_manifest(app_id, dependencies=()):
    return {
        "id": app_id, "name": app_id, "version": "1.0",
        "availability": "listed_only", "summary": "s", "publisher": "Community",
        "dependencies": list(dependencies),
    }


def test_community_submissions_are_rate_limited_per_account(client, user, monkeypatch):
    from eco.api import store

    monkeypatch.setattr(store.submission_limiter, "max_failures", 2)
    for app_id in ("sub-one", "sub-two"):
        response = client.post("/api/submissions", json={
            "manifest": _community_manifest(app_id)
        })
        assert response.status_code == 201

    limited = client.post("/api/submissions", json={
        "manifest": _community_manifest("sub-three")
    })
    assert limited.status_code == 429
    assert "too many applications" in limited.json()["detail"].lower()


def test_community_submission_rejects_unknown_dependencies(client, user):
    response = client.post("/api/submissions", json={
        "manifest": _community_manifest("orphan-app", ["missing-app"])
    })
    assert response.status_code == 422
    assert "not in the catalog" in response.json()["detail"]


def test_community_submission_rejects_dependency_cycles(client, user):
    from eco.core.manifest import AppManifest
    from eco.db import get_sessionmaker
    from eco.services.catalog import upsert_manifest

    existing = AppManifest.from_dict(_community_manifest("legacy-app", ["new-tool"]) | {
        "source": "orb_official"
    })
    with get_sessionmaker()() as db:
        upsert_manifest(db, existing)
        db.commit()

    response = client.post("/api/submissions", json={
        "manifest": _community_manifest("new-tool", ["legacy-app"])
    })
    assert response.status_code == 422
    assert "dependency cycle" in response.json()["detail"]


def test_admin_rechecks_dependency_graph_before_approval(client, user):
    from eco.core.manifest import AppManifest
    from eco.db import get_sessionmaker
    from eco.models import User
    from eco.services.catalog import upsert_manifest
    from sqlalchemy import select

    base = AppManifest.from_dict(_community_manifest("base-tool") | {
        "source": "orb_official"
    })
    with get_sessionmaker()() as db:
        upsert_manifest(db, base)
        db.commit()

    submitted = client.post("/api/submissions", json={
        "manifest": _community_manifest("new-tool", ["base-tool"])
    })
    assert submitted.status_code == 201

    changed = AppManifest.from_dict(_community_manifest("base-tool", ["new-tool"]) | {
        "source": "orb_official"
    })
    with get_sessionmaker()() as db:
        upsert_manifest(db, changed)
        db.scalar(select(User).where(User.username == "ada")).is_admin = True
        db.commit()

    review = client.post(
        f"/api/admin/submissions/{submitted.json()['id']}/review",
        json={"decision": "approve"},
    )
    assert review.status_code == 422
    assert "dependency cycle" in review.json()["detail"]
    assert len(client.get("/api/admin/submissions").json()) == 1


def test_duplicate_pending_app_ids_cannot_publish_twice(client, user):
    from eco.db import get_sessionmaker
    from eco.models import User
    from sqlalchemy import select

    first = client.post("/api/submissions", json={
        "manifest": _community_manifest("same-app-id")
    })
    second = client.post("/api/submissions", json={
        "manifest": _community_manifest("same-app-id")
    })
    assert first.status_code == 201 and second.status_code == 201

    with get_sessionmaker()() as db:
        db.scalar(select(User).where(User.username == "ada")).is_admin = True
        db.commit()

    first_review = client.post(
        f"/api/admin/submissions/{first.json()['id']}/review",
        json={"decision": "approve"},
    )
    assert first_review.status_code == 200

    second_review = client.post(
        f"/api/admin/submissions/{second.json()['id']}/review",
        json={"decision": "approve"},
    )
    assert second_review.status_code == 409
    assert len(client.get("/api/admin/submissions").json()) == 1


def test_invalid_adapter_health_payload_is_reported_as_unhealthy(client, user):
    from eco.integrations import registry
    from eco.core.manifest import AppManifest
    from eco.db import get_sessionmaker
    from eco.services.catalog import upsert_manifest

    manifest = AppManifest.from_dict(dict(
        id="demo-app", name="Demo", version="1.0", source="orb_official",
        availability="integrated", summary="s", publisher="Orb"))
    with get_sessionmaker()() as db:
        upsert_manifest(db, manifest)
        db.commit()

    class InvalidHealthAdapter:
        app_id = "demo-app"
        def on_install(self, user_id): pass
        def on_uninstall(self, user_id): pass
        def launch_route(self, user_id): return "/aegis"
        def health(self): return "yes", "x" * 1000

    registry.register(InvalidHealthAdapter())
    response = client.get("/api/workspace")
    assert response.status_code == 200
    status = next(item for item in response.json()["integrations"] if item["app_id"] == "demo-app")
    assert status["state"] == "unhealthy"
    assert status["detail"] == "Health check failed. Check the integration service logs."


def test_listed_only_app_never_appears_connected_even_with_registered_adapter(client, user):
    from eco.integrations import registry

    class PrematureAdapter:
        app_id = "aegis"
        def on_install(self, user_id): pass
        def on_uninstall(self, user_id): pass
        def launch_route(self, user_id): return "/aegis"
        def health(self): return True, "connected"

    registry.register(PrematureAdapter())
    response = client.get("/api/workspace")
    status = next(item for item in response.json()["integrations"] if item["app_id"] == "aegis")
    assert status["state"] == "not_connected"
    assert status["detail"] == "No integration adapter is registered."
