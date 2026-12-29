import pytest
from fastapi.testclient import TestClient

from docengine.application.auth import (
    AuthError,
    authenticate_user,
    bootstrap_admin,
    create_user,
    hash_password,
    verify_password,
)
from docengine.infrastructure.database import get_db
from docengine.presentation.app import app
from docengine.presentation.security import (
    SESSION_COOKIE,
    create_session_token,
    csrf_token_for_session,
    read_session_token,
)


def test_password_hash_roundtrip():
    hashed = hash_password("s3cret-pass", iterations=1000)
    assert hashed != "s3cret-pass"
    assert hashed.startswith("pbkdf2_sha256$")
    assert verify_password("s3cret-pass", hashed)
    assert not verify_password("wrong-pass", hashed)
    assert not verify_password("s3cret-pass", "corrupted")


def test_session_token_roundtrip_and_tamper():
    token = create_session_token(7, "admin", max_age_seconds=60)
    payload = read_session_token(token)
    assert payload is not None
    assert payload["uid"] == 7 and payload["u"] == "admin"
    assert read_session_token(token + "x") is None
    assert read_session_token(None) is None
    expired = create_session_token(7, "admin", max_age_seconds=-1)
    assert read_session_token(expired) is None


def test_create_user_and_authenticate(repo, session):
    user = create_user(session, repo, "Admin", "strongpass1")
    assert user.username == "admin"
    assert user.password_hash != "strongpass1"
    assert authenticate_user(repo, "admin", "strongpass1").id == user.id
    assert authenticate_user(repo, "ADMIN", "strongpass1").id == user.id
    assert authenticate_user(repo, "admin", "bad-pass") is None
    assert authenticate_user(repo, "missing", "strongpass1") is None
    with pytest.raises(AuthError):
        create_user(session, repo, "admin", "anotherpass")
    with pytest.raises(AuthError):
        create_user(session, repo, "x", "short")


def test_bootstrap_admin_requires_safe_first_password(repo, session):
    with pytest.raises(AuthError, match="ADMIN_USERNAME"):
        bootstrap_admin(session, repo, "", "", production=True)
    with pytest.raises(AuthError, match="débil"):
        bootstrap_admin(session, repo, "admin", "change-this-admin-password", production=True)
    assert repo.count_users() == 0

    created = bootstrap_admin(session, repo, "Admin", "StrongAdminPass123", production=True)
    assert created.username == "admin"
    # Existing users are never overwritten by bootstrap values.
    assert bootstrap_admin(session, repo, "other", "", production=True) is None
    assert repo.count_users() == 1


def test_login_flow_csrf_and_logout(repo, session, issuer):
    create_user(session, repo, "admin", "strongpass1")
    app.dependency_overrides[get_db] = lambda: session
    try:
        client = TestClient(app)

        response = client.get("/businesses", follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"].startswith("/login")
        assert client.get("/api/businesses").status_code == 401
        assert client.get("/health").status_code == 200

        assert client.get("/login").status_code == 200
        bad = client.post("/login", data={"username": "admin", "password": "wrong"})
        assert bad.status_code == 400

        ok = client.post(
            "/login",
            data={"username": "admin", "password": "strongpass1", "next": "/businesses"},
            follow_redirects=False,
        )
        assert ok.status_code == 303
        assert ok.headers["location"] == "/businesses"
        assert client.get("/api/businesses").status_code == 200

        session_token = client.cookies.get(SESSION_COOKIE)
        csrf = csrf_token_for_session(session_token)
        form_page = client.get("/businesses/new")
        assert form_page.status_code == 200
        assert f'name="_csrf" value="{csrf}"' in form_page.text

        # State-changing request without CSRF is rejected.
        assert client.post("/logout", data={}).status_code == 400

        # Valid CSRF: the downstream handler still receives the submitted form.
        created = client.post(
            "/businesses",
            data={
                "_csrf": csrf,
                "issuer_id": str(issuer.id),
                "status": "active",
                "legal_name": "Cliente Prueba C.A.",
                "trade_name": "Cliente Prueba",
                "tax_id": "J-40123456-7",
            },
            follow_redirects=False,
        )
        assert created.status_code == 303
        assert created.headers["location"].startswith("/businesses/")

        logged_out = client.post("/logout", data={"_csrf": csrf}, follow_redirects=False)
        assert logged_out.status_code == 303
        assert logged_out.headers["location"] == "/login"
        assert client.get("/api/businesses").status_code == 401
    finally:
        app.dependency_overrides.clear()
