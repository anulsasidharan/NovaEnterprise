"""
Phase 3 auth & RBAC tests — covers P3-1 and P3-2.

Functional requirements exercised:
  F-AUTH-1  POST /api/v1/auth/token returns a JWT for valid credentials
  F-AUTH-2  Invalid credentials → 401
  F-AUTH-3  Demo token endpoint returns a token for every valid role
  F-AUTH-4  Invalid role → 400
  F-AUTH-5  GET /me returns sub and role from the token
  F-AUTH-6  Unauthenticated call to protected route → 401
  F-AUTH-7  viewer cannot access admin-only route → 403
  F-AUTH-8  analyst cannot access admin-only route → 403
  F-AUTH-9  admin can access admin-only route → 200
  F-AUTH-10 analyst and admin can access analyst-only route → 200
  F-AUTH-11 viewer cannot access analyst-only route → 403
  F-AUTH-12 Every response carries X-Request-ID header
  F-AUTH-13 Caller-supplied X-Request-ID is echoed back unchanged
"""
import pytest


# ── Login (password flow) ─────────────────────────────────────────────────────

def test_login_valid_analyst(client):
    resp = client.post(
        "/api/v1/auth/token",
        data={"username": "analyst@nova.com", "password": "analyst123"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"
    assert body["role"] == "analyst"


def test_login_valid_admin(client):
    resp = client.post(
        "/api/v1/auth/token",
        data={"username": "admin@nova.com", "password": "admin123"},
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"


def test_login_wrong_password(client):
    resp = client.post(
        "/api/v1/auth/token",
        data={"username": "analyst@nova.com", "password": "wrong-password"},
    )
    assert resp.status_code == 401


def test_login_unknown_user(client):
    resp = client.post(
        "/api/v1/auth/token",
        data={"username": "ghost@nova.com", "password": "anything"},
    )
    assert resp.status_code == 401


# ── Demo token endpoint ───────────────────────────────────────────────────────

@pytest.mark.parametrize("role", ["viewer", "analyst", "admin"])
def test_demo_token_all_roles(client, role):
    resp = client.get(f"/api/v1/auth/demo-token/{role}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["role"] == role
    assert body["token_type"] == "bearer"
    assert len(body["access_token"]) > 20


def test_demo_token_invalid_role(client):
    resp = client.get("/api/v1/auth/demo-token/superuser")
    assert resp.status_code == 400


# ── /me endpoint ──────────────────────────────────────────────────────────────

def test_me_returns_role(client, analyst_token):
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {analyst_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["role"] == "analyst"
    assert "sub" in body


def test_me_unauthenticated(client):
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_me_bad_token(client):
    resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert resp.status_code == 401


# ── RBAC: admin-only route ────────────────────────────────────────────────────

def test_admin_route_allows_admin(client, admin_token):
    resp = client.get("/api/v1/auth/admin-only", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200


def test_admin_route_rejects_analyst(client, analyst_token):
    resp = client.get("/api/v1/auth/admin-only", headers={"Authorization": f"Bearer {analyst_token}"})
    assert resp.status_code == 403


def test_admin_route_rejects_viewer(client, viewer_token):
    resp = client.get("/api/v1/auth/admin-only", headers={"Authorization": f"Bearer {viewer_token}"})
    assert resp.status_code == 403


def test_admin_route_unauthenticated(client):
    resp = client.get("/api/v1/auth/admin-only")
    assert resp.status_code == 401


# ── RBAC: analyst-or-admin route ─────────────────────────────────────────────

def test_analyst_route_allows_analyst(client, analyst_token):
    resp = client.get("/api/v1/auth/analyst-only", headers={"Authorization": f"Bearer {analyst_token}"})
    assert resp.status_code == 200


def test_analyst_route_allows_admin(client, admin_token):
    resp = client.get("/api/v1/auth/analyst-only", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200


def test_analyst_route_rejects_viewer(client, viewer_token):
    resp = client.get("/api/v1/auth/analyst-only", headers={"Authorization": f"Bearer {viewer_token}"})
    assert resp.status_code == 403


# ── Request-ID middleware ─────────────────────────────────────────────────────

def test_x_request_id_on_every_response(client):
    resp = client.get("/health/live")
    assert "x-request-id" in resp.headers
    assert len(resp.headers["x-request-id"]) > 0


def test_x_request_id_propagated_when_supplied(client):
    custom_id = "my-trace-id-abc123"
    resp = client.get("/health/live", headers={"X-Request-ID": custom_id})
    assert resp.headers.get("x-request-id") == custom_id


def test_x_request_id_generated_when_absent(client):
    resp = client.get("/health/ready")
    rid = resp.headers.get("x-request-id", "")
    assert len(rid) == 36  # UUID v4 format


# ── Health endpoints ──────────────────────────────────────────────────────────

def test_health_live(client):
    resp = client.get("/health/live")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_health_ready(client):
    resp = client.get("/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert "llm" in body["checks"]
    assert "redis" in body["checks"]
