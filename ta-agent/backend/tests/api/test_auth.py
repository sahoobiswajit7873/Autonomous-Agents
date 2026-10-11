"""
API integration tests for auth endpoints — R1, R2.
"""
import pytest

CSRF = {"X-Requested-With": "ta-web"}


def _register(client, email="user@example.com", password="password123"):
    return client.post("/api/auth/register", json={"email": email, "password": password})


def _login(client, email="user@example.com", password="password123"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


# ── Register ──────────────────────────────────────────────────────────────────

def test_register_success(client):
    r = _register(client)
    assert r.status_code == 201
    data = r.json()
    assert "id" in data
    assert data["email"] == "user@example.com"
    assert "password" not in data
    assert "password_hash" not in data

def test_register_duplicate_email(client):
    _register(client)
    r = _register(client)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "EMAIL_EXISTS"

def test_register_password_too_short(client):
    r = _register(client, password="short")
    assert r.status_code == 422

def test_register_empty_password(client):
    r = _register(client, password="")
    assert r.status_code == 422

def test_register_no_password_field(client):
    r = client.post("/api/auth/register", json={"email": "x@x.com"})
    assert r.status_code == 422


# ── Login ─────────────────────────────────────────────────────────────────────

def test_login_success_sets_cookie(client):
    _register(client)
    r = _login(client)
    assert r.status_code == 200
    assert "ta_session" in r.cookies
    data = r.json()
    assert data["email"] == "user@example.com"

def test_login_wrong_password(client):
    _register(client)
    r = _login(client, password="wrongpass")
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "INVALID_CREDENTIALS"

def test_login_unknown_email(client):
    r = _login(client, email="nobody@example.com")
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "INVALID_CREDENTIALS"

def test_login_does_not_reveal_which_field_wrong(client):
    _register(client)
    r1 = _login(client, password="wrong")
    r2 = _login(client, email="nobody@x.com")
    # Both return same code
    assert r1.json()["detail"]["code"] == r2.json()["detail"]["code"] == "INVALID_CREDENTIALS"


# ── /me ───────────────────────────────────────────────────────────────────────

def test_me_without_cookie_returns_401(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 401

def test_me_with_valid_session(client):
    _register(client, email="me@example.com")
    login_r = _login(client, email="me@example.com")
    cookie = login_r.cookies["ta_session"]
    r = client.get("/api/auth/me", cookies={"ta_session": cookie})
    assert r.status_code == 200
    assert r.json()["email"] == "me@example.com"


# ── Logout ────────────────────────────────────────────────────────────────────

def test_logout_without_csrf_header_returns_403(client):
    r = client.post("/api/auth/logout")
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "CSRF_HEADER_MISSING"

def test_logout_with_csrf_header_returns_204(client):
    _register(client)
    _login(client)
    r = client.post("/api/auth/logout", headers=CSRF)
    assert r.status_code == 204
