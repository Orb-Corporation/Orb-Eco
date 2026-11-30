from eco.integrations import registry


def test_store_lists_only_real_catalog(client):
    page = client.get("/api/store/apps").json()
    assert {a["id"] for a in page["items"]} == {"libreoffice", "orboffice", "aegis", "spes", "flow"}
    assert client.get("/api/store/apps", params={"q": "Document Foundation"}).json()["total"] == 1
    assert client.get("/api/store/apps", params={"q": "libre"}).json()["total"] == 2
    assert client.get("/api/store/apps", params={"availability": "listed_only"}).json()["total"] == 4
    assert client.get("/api/store/apps", params={"q": "%"}).json()["total"] == 0   # wildcard is escaped
    assert client.get("/api/store/apps/nope").status_code == 404


def test_listed_only_cannot_be_installed(client, user):
    r = client.post("/api/apps/orboffice/install")
    assert r.status_code == 409


def test_external_app_is_linked_not_installed(client, user):
    r = client.post("/api/apps/libreoffice/install")
    assert r.status_code == 201
    body = r.json()
    assert body["state"] == "linked" and body["installed_version"] is None
    assert client.post("/api/apps/libreoffice/install").status_code == 201   # idempotent
    launch = client.post("/api/apps/libreoffice/launch").json()
    assert launch == {"mode": "external", "url": "https://www.libreoffice.org/", "route": None}
    assert client.delete("/api/apps/libreoffice").status_code == 204
    assert client.get("/api/apps").json() == []


def test_requires_sign_in(client):
    assert client.post("/api/apps/libreoffice/install").status_code == 401


def _integrated_app(client):
    from eco.core.manifest import AppManifest
    from eco.db import get_sessionmaker
    from eco.services.catalog import upsert_manifest
    m = AppManifest.from_dict(dict(id="demo-app", name="Demo", version="1.0", source="orb_official",
                                   availability="integrated", summary="s", publisher="Orb",
                                   permissions=["files.read"]))
    with get_sessionmaker()() as db:
        upsert_manifest(db, m)
        db.commit()


def test_integrated_app_needs_a_registered_adapter(client, user):
    _integrated_app(client)
    assert client.get("/api/store/apps/demo-app").json()["can_install"] is False
    assert client.post("/api/apps/demo-app/install").status_code == 409

    class Adapter:
        app_id = "demo-app"
        installed = []
        def on_install(self, user_id): self.installed.append(user_id)
        def on_uninstall(self, user_id): pass
        def launch_route(self, user_id): return "/demo"
        def health(self): return True, "ok"
    adapter = Adapter()
    registry.register(adapter)
    assert client.get("/api/store/apps/demo-app").json()["can_install"] is True
    r = client.post("/api/apps/demo-app/install")
    assert r.status_code == 201 and r.json()["state"] == "enabled" and r.json()["installed_version"] == "1.0"
    assert adapter.installed
    assert client.post("/api/apps/demo-app/launch").json()["mode"] == "integrated"


def test_grants_only_declared_scopes_and_cleared_on_remove(client, user):
    _integrated_app(client)

    class Adapter:
        app_id = "demo-app"
        def on_install(self, u): pass
        def on_uninstall(self, u): pass
        def launch_route(self, u): return "/demo"
        def health(self): return True, "ok"
    registry.register(Adapter())
    client.post("/api/apps/demo-app/install")
    assert client.put("/api/apps/demo-app/grants", json={"scopes": ["files.write"]}).status_code == 422
    assert client.put("/api/apps/demo-app/grants", json={"scopes": ["files.read"]}).json() == ["files.read"]
    assert client.get("/api/apps").json()[0]["granted_scopes"] == ["files.read"]
    client.delete("/api/apps/demo-app")
    client.post("/api/apps/demo-app/install")
    assert client.get("/api/apps").json()[0]["granted_scopes"] == []


def test_reviews_require_workspace_membership(client, user):
    assert client.put("/api/store/apps/libreoffice/reviews", json={"rating": 5}).status_code == 403
    client.post("/api/apps/libreoffice/install")
    assert client.put("/api/store/apps/libreoffice/reviews", json={"rating": 4, "body": "ok"}).status_code == 200
    assert client.get("/api/store/apps/libreoffice").json()["rating_average"] == 4.0
    assert client.put("/api/store/apps/libreoffice/reviews", json={"rating": 9}).status_code == 422


def test_update_is_not_reported_or_marked_without_real_adapter_update(client, user):
    _integrated_app(client)

    class Adapter:
        app_id = "demo-app"
        def on_install(self, user_id): pass
        def on_uninstall(self, user_id): pass
        def launch_route(self, user_id): return "/demo"
        def health(self): return True, "ok"

    registry.register(Adapter())
    assert client.post("/api/apps/demo-app/install").status_code == 201

    from eco.core.manifest import AppManifest
    from eco.db import get_sessionmaker
    from eco.services.catalog import upsert_manifest
    manifest = AppManifest.from_dict(dict(
        id="demo-app", name="Demo", version="2.0", source="orb_official",
        availability="integrated", summary="s", publisher="Orb"))
    with get_sessionmaker()() as db:
        upsert_manifest(db, manifest)
        db.commit()

    installed = client.get("/api/apps").json()[0]
    assert installed["installed_version"] == "1.0"
    assert installed["update_available"] is False
    assert client.post("/api/apps/demo-app/update").status_code == 501
    assert client.get("/api/apps").json()[0]["installed_version"] == "1.0"


def test_external_apps_cannot_receive_eco_core_permission_grants(client, user):
    from eco.core.manifest import AppManifest
    from eco.db import get_sessionmaker
    from eco.services.catalog import upsert_manifest
    manifest = AppManifest.from_dict(dict(
        id="external-tool", name="External Tool", version="1.0", source="external",
        availability="external", summary="s", publisher="Vendor",
        launch_url="https://example.org/", permissions=["files.read"]))
    with get_sessionmaker()() as db:
        upsert_manifest(db, manifest)
        db.commit()
    assert client.post("/api/apps/external-tool/install").status_code == 201
    assert client.put("/api/apps/external-tool/grants", json={"scopes": ["files.read"]}).status_code == 409


def test_integration_launch_failure_is_logged_and_sanitized(client, user):
    _integrated_app(client)

    class BrokenAdapter:
        app_id = "demo-app"
        def on_install(self, user_id): pass
        def on_uninstall(self, user_id): pass
        def launch_route(self, user_id): raise RuntimeError("private integration traceback")
        def health(self): return False, "unavailable"

    registry.register(BrokenAdapter())
    assert client.post("/api/apps/demo-app/install").status_code == 201
    response = client.post("/api/apps/demo-app/launch")
    assert response.status_code == 502
    assert "private integration traceback" not in response.text


def test_integration_adapter_cannot_return_an_external_launch_route(client, user):
    _integrated_app(client)

    class InvalidRouteAdapter:
        app_id = "demo-app"
        def on_install(self, user_id): pass
        def on_uninstall(self, user_id): pass
        def launch_route(self, user_id): return "https://outside.example/"
        def health(self): return True, "ok"

    registry.register(InvalidRouteAdapter())
    assert client.post("/api/apps/demo-app/install").status_code == 201
    response = client.post("/api/apps/demo-app/launch")
    assert response.status_code == 502
    assert "outside.example" not in response.text


def test_real_update_adapter_advances_version_only_after_success(client, user):
    _integrated_app(client)
    calls = []

    class UpdatingAdapter:
        app_id = "demo-app"
        def on_install(self, user_id): pass
        def on_uninstall(self, user_id): pass
        def on_update(self, user_id, old_version, new_version):
            calls.append((user_id, old_version, new_version))
        def launch_route(self, user_id): return "/demo"
        def health(self): return True, "ok"

    registry.register(UpdatingAdapter())
    assert client.post("/api/apps/demo-app/install").status_code == 201

    from eco.core.manifest import AppManifest
    from eco.db import get_sessionmaker
    from eco.services.catalog import upsert_manifest
    manifest = AppManifest.from_dict(dict(
        id="demo-app", name="Demo", version="2.0", source="orb_official",
        availability="integrated", summary="s", publisher="Orb"))
    with get_sessionmaker()() as db:
        upsert_manifest(db, manifest)
        db.commit()

    before = client.get("/api/apps").json()[0]
    assert before["update_available"] is True
    response = client.post("/api/apps/demo-app/update")
    assert response.status_code == 200
    assert response.json()["installed_version"] == "2.0"
    assert response.json()["update_available"] is False
    assert calls == [(user["user"]["id"], "1.0", "2.0")]


def test_failed_real_update_keeps_the_installed_version(client, user):
    _integrated_app(client)

    class FailingUpdateAdapter:
        app_id = "demo-app"
        def on_install(self, user_id): pass
        def on_uninstall(self, user_id): pass
        def on_update(self, user_id, old_version, new_version):
            raise RuntimeError("private update traceback")
        def launch_route(self, user_id): return "/demo"
        def health(self): return True, "ok"

    registry.register(FailingUpdateAdapter())
    assert client.post("/api/apps/demo-app/install").status_code == 201

    from eco.core.manifest import AppManifest
    from eco.db import get_sessionmaker
    from eco.services.catalog import upsert_manifest
    manifest = AppManifest.from_dict(dict(
        id="demo-app", name="Demo", version="2.0", source="orb_official",
        availability="integrated", summary="s", publisher="Orb"))
    with get_sessionmaker()() as db:
        upsert_manifest(db, manifest)
        db.commit()

    response = client.post("/api/apps/demo-app/update")
    assert response.status_code == 502
    assert "private update traceback" not in response.text
    installed = client.get("/api/apps").json()[0]
    assert installed["installed_version"] == "1.0"
    assert installed["update_available"] is True
