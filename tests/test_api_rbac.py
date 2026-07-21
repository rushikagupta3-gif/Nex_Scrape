"""
Tests for the role-based access control wired into api.py:
  - /auth/me reports the caller's own role
  - /auth/users/role lets an admin change roles and blocks everyone else
  - require_admin-style 403s for anonymous/non-admin callers

The underlying auth calls are monkeypatched so these tests exercise only
the auth/role plumbing — not a live DB.
"""
import pytest
from fastapi.testclient import TestClient

import api


@pytest.fixture
def client(monkeypatch):
    # Seed two fake sessions directly into the in-memory token store —
    # bypasses real login so tests don't need a DB round-trip.
    monkeypatch.setitem(api._active_tokens, "admin-token", "admin_user")
    monkeypatch.setitem(api._active_tokens, "user-token", "regular_user")

    # Make role lookups deterministic without touching MongoDB
    roles = {"admin_user": "admin", "regular_user": "user"}
    monkeypatch.setattr(api, "is_admin", lambda u: roles.get(u) == "admin")
    monkeypatch.setattr(api, "get_user_role", lambda u: roles.get(u, "user"))

    return TestClient(api.app)


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# ── /auth/me ─────────────────────────────────────────────────────────────

def test_whoami_reports_role(client):
    r = client.get("/auth/me", headers=_auth("admin-token"))
    assert r.status_code == 200
    assert r.json() == {"username": "admin_user", "role": "admin"}

    r = client.get("/auth/me", headers=_auth("user-token"))
    assert r.status_code == 200
    assert r.json() == {"username": "regular_user", "role": "user"}


def test_whoami_requires_auth(client):
    r = client.get("/auth/me")
    assert r.status_code in (401, 403)


# ── /auth/users/role ─────────────────────────────────────────────────────

def test_change_role_blocked_for_non_admin(client):
    r = client.post("/auth/users/role",
                    json={"username": "regular_user", "role": "admin"},
                    headers=_auth("user-token"))
    assert r.status_code == 403


def test_change_role_blocked_for_anonymous(client):
    r = client.post("/auth/users/role",
                    json={"username": "regular_user", "role": "admin"})
    assert r.status_code in (401, 403)


def test_change_role_allowed_for_admin(client, monkeypatch):
    calls = []

    def fake_set_user_role(acting, target, new_role):
        calls.append((acting, target, new_role))
        return True, f"{target} is now '{new_role}'."

    monkeypatch.setattr(api, "set_user_role", fake_set_user_role)

    r = client.post("/auth/users/role",
                    json={"username": "regular_user", "role": "admin"},
                    headers=_auth("admin-token"))
    assert r.status_code == 200
    assert calls == [("admin_user", "regular_user", "admin")]


def test_change_role_propagates_failure_message(client, monkeypatch):
    monkeypatch.setattr(api, "set_user_role",
                        lambda acting, target, role: (False, "Target user not found."))
    r = client.post("/auth/users/role",
                    json={"username": "ghost", "role": "admin"},
                    headers=_auth("admin-token"))
    assert r.status_code == 400
    assert "not found" in r.json()["detail"].lower()


# ── require_admin dependency ─────────────────────────────────────────────

def test_require_admin_rejects_regular_user():
    with pytest.raises(Exception) as exc_info:
        api.require_admin(username="regular_user")
    assert getattr(exc_info.value, "status_code", None) == 403


def test_require_admin_allows_admin(monkeypatch):
    monkeypatch.setattr(api, "is_admin", lambda u: u == "admin_user")
    assert api.require_admin(username="admin_user") == "admin_user"
