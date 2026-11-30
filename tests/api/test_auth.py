from conftest import PASSWORD


def test_register_sets_session_and_me_works(client, user):
    assert client.get("/api/me").json()["username"] == "ada"
    assert user["token"]


def test_duplicate_username_or_email_rejected(client, user, make_user):
    r = client.post("/api/auth/register", json={"username": "ADA", "email": "other@example.org", "password": PASSWORD})
    assert r.status_code == 409


def test_weak_password_rejected(client):
    r = client.post("/api/auth/register", json={"username": "bob", "email": "bob@example.org", "password": "short"})
    assert r.status_code == 422


def test_ip_limiter_counts_failed_signins_not_successful_signins(client, user):
    from eco.api import auth

    assert client.post("/api/auth/login", json={
        "identifier": "ada", "password": PASSWORD
    }).status_code == 200
    assert not auth.login_ip_limiter._failures

    assert client.post("/api/auth/login", json={
        "identifier": "ada", "password": "incorrect password here"
    }).status_code == 401
    assert auth.login_ip_limiter._failures


def test_login_wrong_password_then_rate_limited(client, user):
    client.post("/api/auth/logout")
    for _ in range(5):
        assert client.post("/api/auth/login", json={"identifier": "ada", "password": "nope-nope-nope"}).status_code == 401
    assert client.post("/api/auth/login", json={"identifier": "ada", "password": PASSWORD}).status_code == 429


def test_login_by_email_and_logout_revokes_session(client, user):
    client.post("/api/auth/logout")
    assert client.get("/api/me").status_code == 401
    r = client.post("/api/auth/login", json={"identifier": "ada@example.org", "password": PASSWORD})
    assert r.status_code == 200
    token = r.json()["token"]
    client.post("/api/auth/logout")
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_unsafe_request_without_client_header_is_blocked(client, user):
    r = client.post("/api/auth/logout", headers={"X-Eco-Client": ""})
    assert r.status_code == 403


def test_invalid_authorization_schemes_do_not_bypass_csrf_check(client, user):
    for authorization in ("Basic dXNlcjpwYXNz", "Bearer ", "Token abc"):
        response = client.post(
            "/api/auth/logout",
            headers={"Authorization": authorization, "X-Eco-Client": ""},
        )
        assert response.status_code == 403


def test_password_change_revokes_other_sessions(client, user):
    current = user["token"]
    other = client.post("/api/auth/login", json={"identifier": "ada", "password": PASSWORD}).json()["token"]
    r = client.post("/api/me/password",
                    headers={"Authorization": f"Bearer {current}"},
                    json={"current_password": PASSWORD, "new_password": "another long password"})
    assert r.status_code == 204
    assert client.get("/api/me", headers={"Authorization": f"Bearer {other}"}).status_code == 401
    assert client.get("/api/me", headers={"Authorization": f"Bearer {current}"}).status_code == 200


def test_recovery_flow(client, user, monkeypatch):
    sent = []
    class Capture:
        def send_recovery(self, to, link): sent.append((to, link))
    monkeypatch.setattr("eco.api.auth.get_mailer", lambda settings: Capture())
    assert client.post("/api/auth/recovery/request", json={"identifier": "nobody"}).status_code == 202
    assert sent == []
    assert client.post("/api/auth/recovery/request", json={"identifier": "ada"}).status_code == 202
    token = sent[0][1].split("token=")[1]
    assert client.post("/api/auth/recovery/confirm", json={"token": token, "new_password": "brand new password"}).status_code == 204
    assert client.post("/api/auth/recovery/confirm", json={"token": token, "new_password": "brand new password"}).status_code == 400
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"identifier": "ada", "password": "brand new password"}).status_code == 200


def test_delete_account(client, user):
    assert client.request("DELETE", "/api/me", json={"password": "wrong wrong wrong"}).status_code == 403
    assert client.request("DELETE", "/api/me", json={"password": PASSWORD}).status_code == 204
    assert client.get("/api/me").status_code == 401



def test_registration_is_rate_limited(client, user):
    for _ in range(9):
        assert client.post("/api/auth/register", json={
            "username": "ada", "email": "ada@example.org", "password": PASSWORD
        }).status_code == 409
    assert client.post("/api/auth/register", json={
        "username": "newuser", "email": "new@example.org", "password": PASSWORD
    }).status_code == 429


def test_recovery_requests_are_rate_limited_without_account_enumeration(client, user):
    responses = [
        client.post("/api/auth/recovery/request", json={"identifier": "not-a-user"})
        for _ in range(6)
    ]
    assert all(r.status_code == 202 for r in responses)
    assert len({r.json()["detail"] for r in responses}) == 1


def test_profile_rejects_blank_name_and_normalizes_spacing(client, user):
    assert client.patch("/api/me", json={"display_name": "   "}).status_code == 422
    response = client.patch("/api/me", json={"display_name": "  Ada   Lovelace  "})
    assert response.status_code == 200
    assert response.json()["display_name"] == "Ada Lovelace"


def test_readiness_endpoint_checks_database(client):
    response = client.get("/api/health/ready")
    assert response.status_code == 200
    assert response.json()["database"] == "ok"
    assert response.headers["x-frame-options"] == "DENY"


def test_browser_auth_uses_httponly_cookie_without_returning_bearer_token(client):
    response = client.post(
        "/api/auth/register",
        headers={"X-Eco-Client": "web"},
        json={
            "username": "browser_user",
            "email": "browser@example.org",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201
    assert response.json()["token"] is None
    assert "eco_session" in response.cookies
    assert client.get("/api/me").json()["username"] == "browser_user"



def test_browser_login_uses_httponly_cookie_without_returning_bearer_token(client, user):
    client.post("/api/auth/logout")
    response = client.post(
        "/api/auth/login",
        headers={"X-Eco-Client": "web"},
        json={"identifier": "ada", "password": PASSWORD},
    )
    assert response.status_code == 200
    assert response.json()["token"] is None
    assert "eco_session" in response.cookies
    assert client.get("/api/me").json()["username"] == "ada"

def test_repeated_recovery_request_preserves_active_link_and_sends_one_email(client, user, monkeypatch):
    from eco.security.ratelimit import FailureLimiter

    sent = []

    class Capture:
        def send_recovery(self, to, link):
            sent.append((to, link))

    monkeypatch.setattr("eco.api.auth.get_mailer", lambda settings: Capture())
    monkeypatch.setattr("eco.api.auth.recovery_limiter", FailureLimiter(max_failures=5, window_seconds=900))

    first = client.post("/api/auth/recovery/request", json={"identifier": "ada"})
    second = client.post("/api/auth/recovery/request", json={"identifier": "ada"})

    assert first.status_code == second.status_code == 202
    assert len(sent) == 1
    token = sent[0][1].split("token=")[1]
    assert client.post("/api/auth/recovery/confirm", json={
        "token": token, "new_password": "replacement password"
    }).status_code == 204

