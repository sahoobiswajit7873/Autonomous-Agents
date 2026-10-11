"""
API integration tests for project and document endpoints — R3, R4.
"""
import pytest
import app.core.url_safety as url_safety_mod

CSRF = {"X-Requested-With": "ta-web"}


def _allow_private(monkeypatch):
    """Bypass URL validation for tests using localhost/private URLs.
    Patch validate_target_url itself rather than get_settings to avoid
    clobbering settings needed by security/crypto modules.
    """
    monkeypatch.setattr(url_safety_mod, "validate_target_url", lambda url: url)


def _register_and_login(client, email="owner@example.com", password="password123"):
    client.post("/api/auth/register", json={"email": email, "password": password})
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    return r.cookies["ta_session"]


def _create_project(client, cookie, name="Test Project", base_url="http://example.com:9999"):
    return client.post(
        "/api/projects",
        headers=CSRF,
        cookies={"ta_session": cookie},
        data={"name": name, "base_url": base_url, "doc_types": "OTHER"},
        files=[("files", ("doc.txt", b"requirement content", "text/plain"))],
    )


# ── Create project ─────────────────────────────────────────────────────────────

def test_create_project_success(client, monkeypatch):
    _allow_private(monkeypatch)
    cookie = _register_and_login(client)
    r = _create_project(client, cookie)
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Test Project"
    assert data["status"] == "CREATED"
    assert len(data["documents"]) == 1
    assert data["documents"][0]["doc_type"] == "OTHER"

def test_create_project_without_auth(client, monkeypatch):
    _allow_private(monkeypatch)
    r = client.post(
        "/api/projects",
        headers=CSRF,
        data={"name": "X", "base_url": "http://x.com", "doc_types": "OTHER"},
        files=[("files", ("f.txt", b"x", "text/plain"))],
    )
    assert r.status_code == 401

def test_create_project_missing_csrf(client, monkeypatch):
    _allow_private(monkeypatch)
    cookie = _register_and_login(client)
    r = client.post(
        "/api/projects",
        cookies={"ta_session": cookie},
        data={"name": "X", "base_url": "http://x.com:9999", "doc_types": "OTHER"},
        files=[("files", ("f.txt", b"x", "text/plain"))],
    )
    assert r.status_code == 403

def test_create_project_bad_file_extension(client, monkeypatch):
    _allow_private(monkeypatch)
    cookie = _register_and_login(client)
    r = client.post(
        "/api/projects",
        headers=CSRF,
        cookies={"ta_session": cookie},
        data={"name": "X", "base_url": "http://x.com:9999", "doc_types": "OTHER"},
        files=[("files", ("data.csv", b"a,b,c", "text/csv"))],
    )
    assert r.status_code == 422


# ── List projects ──────────────────────────────────────────────────────────────

def test_list_projects_returns_own_projects(client, monkeypatch):
    _allow_private(monkeypatch)
    cookie = _register_and_login(client)
    _create_project(client, cookie, name="P1")
    _create_project(client, cookie, name="P2")
    r = client.get("/api/projects", cookies={"ta_session": cookie})
    assert r.status_code == 200
    names = [p["name"] for p in r.json()]
    assert "P1" in names
    assert "P2" in names

def test_list_projects_no_auth_returns_401(client):
    r = client.get("/api/projects")
    assert r.status_code == 401


# ── Get project ────────────────────────────────────────────────────────────────

def test_get_project_success(client, monkeypatch):
    _allow_private(monkeypatch)
    cookie = _register_and_login(client)
    create_r = _create_project(client, cookie)
    project_id = create_r.json()["id"]
    r = client.get(f"/api/projects/{project_id}", cookies={"ta_session": cookie})
    assert r.status_code == 200
    assert r.json()["id"] == project_id

def test_get_project_other_user_returns_404(client, monkeypatch):
    _allow_private(monkeypatch)
    cookie1 = _register_and_login(client, email="owner@x.com")
    create_r = _create_project(client, cookie1)
    project_id = create_r.json()["id"]

    cookie2 = _register_and_login(client, email="other@x.com")
    r = client.get(f"/api/projects/{project_id}", cookies={"ta_session": cookie2})
    assert r.status_code == 404
