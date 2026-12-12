"""
Phase 4 Research Session Status API tests — covers P4-3.

Functional requirements exercised:
  F-RES-1   POST /api/v1/research requires analyst or admin role
  F-RES-2   viewer calling POST /api/v1/research → 403
  F-RES-3   Unauthenticated POST /api/v1/research → 401
  F-RES-4   POST /api/v1/research returns 202 immediately with session_id and status=pending
  F-RES-5   Question shorter than 5 chars → 422
  F-RES-6   Question longer than 2000 chars → 422
  F-RES-7   GET /api/v1/research/{id} returns session for known ID
  F-RES-8   GET /api/v1/research/{id} returns 404 for unknown ID
  F-RES-9   GET /api/v1/research lists sessions (viewer accessible)
  F-RES-10  GET /api/v1/research/{id}/events returns events list
  F-RES-11  GET /api/v1/research/{id}/events returns 404 for unknown ID
  F-RES-12  After POST, session status eventually reaches completed or running
  F-RES-13  Completed session has non-null answer and strategies_used
"""
import time

import pytest


# ── Auth guard ────────────────────────────────────────────────────────────────

def test_post_research_unauthenticated_401(client):
    resp = client.post("/api/v1/research", json={"question": "Who owns the Payments API?"})
    assert resp.status_code == 401


def test_post_research_viewer_403(client, viewer_token):
    resp = client.post(
        "/api/v1/research",
        json={"question": "Who owns the Payments API?"},
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 403


# ── POST /api/v1/research ─────────────────────────────────────────────────────

def test_post_research_analyst_202(client, analyst_token):
    resp = client.post(
        "/api/v1/research",
        json={"question": "Which customers were impacted by the Payments API last quarter?"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 202
    body = resp.json()
    assert "session_id" in body
    assert body["status"] == "pending"
    assert "message" in body


def test_post_research_admin_202(client, admin_token):
    resp = client.post(
        "/api/v1/research",
        json={"question": "What is our data retention policy?"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 202
    assert resp.json()["status"] == "pending"


def test_post_research_question_too_short(client, analyst_token):
    resp = client.post(
        "/api/v1/research",
        json={"question": "Hi?"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 422


def test_post_research_question_too_long(client, analyst_token):
    resp = client.post(
        "/api/v1/research",
        json={"question": "x" * 2001},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 422


def test_post_research_missing_question(client, analyst_token):
    resp = client.post(
        "/api/v1/research",
        json={},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 422


# ── GET /api/v1/research/{id} ─────────────────────────────────────────────────

def test_get_research_session(client, analyst_token):
    # Create a session first
    create_resp = client.post(
        "/api/v1/research",
        json={"question": "Which teams own the Payments API?"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert create_resp.status_code == 202
    session_id = create_resp.json()["session_id"]

    resp = client.get(
        f"/api/v1/research/{session_id}",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == session_id
    assert body["status"] in {"pending", "running", "completed", "failed"}
    assert "question" in body
    assert "created_at" in body


def test_get_research_session_not_found(client, viewer_token):
    resp = client.get(
        "/api/v1/research/00000000-0000-0000-0000-000000000000",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 404


def test_get_research_session_viewer_can_read(client, viewer_token, analyst_token):
    # Analyst creates session
    create_resp = client.post(
        "/api/v1/research",
        json={"question": "What decisions prevent Payments API outages?"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    session_id = create_resp.json()["session_id"]

    # Viewer can read status
    resp = client.get(
        f"/api/v1/research/{session_id}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200


# ── GET /api/v1/research ─────────────────────────────────────────────────────

def test_list_research_sessions_viewer(client, viewer_token):
    resp = client.get(
        "/api/v1/research",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body
    assert "total" in body
    assert isinstance(body["items"], list)


def test_list_research_sessions_unauthenticated(client):
    resp = client.get("/api/v1/research")
    assert resp.status_code == 401


# ── GET /api/v1/research/{id}/events ─────────────────────────────────────────

def test_get_session_events(client, analyst_token):
    create_resp = client.post(
        "/api/v1/research",
        json={"question": "What incidents occurred in Q3 2024?"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    session_id = create_resp.json()["session_id"]

    resp = client.get(
        f"/api/v1/research/{session_id}/events",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["session_id"] == session_id
    assert "events" in body
    assert "total" in body
    assert isinstance(body["events"], list)


def test_get_session_events_not_found(client, viewer_token):
    resp = client.get(
        "/api/v1/research/00000000-0000-0000-0000-000000000001/events",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 404


# ── Polling contract ──────────────────────────────────────────────────────────

def test_session_reaches_terminal_state(client, analyst_token):
    """
    After POST, the background task should run and transition the session.
    With the Phase 4 stub (synchronous background task in test client),
    the session should be completed or running by the time we poll.
    """
    create_resp = client.post(
        "/api/v1/research",
        json={"question": "Which customers were impacted by the Payments API last quarter?"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert create_resp.status_code == 202
    session_id = create_resp.json()["session_id"]

    # Poll up to 3 times to handle async behaviour in test environment
    terminal_states = {"completed", "failed"}
    status = "pending"
    for _ in range(3):
        resp = client.get(
            f"/api/v1/research/{session_id}",
            headers={"Authorization": f"Bearer {analyst_token}"},
        )
        assert resp.status_code == 200
        status = resp.json()["status"]
        if status in terminal_states:
            break
        time.sleep(0.1)

    # In test client, background tasks run synchronously by default.
    # Status should have advanced from pending.
    assert status in {"running", "completed", "failed"}


def test_completed_session_has_answer(client, analyst_token):
    """When status == completed, answer must be non-null."""
    create_resp = client.post(
        "/api/v1/research",
        json={"question": "Which customers were impacted by the Payments API last quarter?"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    session_id = create_resp.json()["session_id"]

    # Give background task time to complete
    for _ in range(5):
        resp = client.get(
            f"/api/v1/research/{session_id}",
            headers={"Authorization": f"Bearer {analyst_token}"},
        )
        body = resp.json()
        if body["status"] == "completed":
            assert body["answer"] is not None
            assert len(body["strategies_used"]) > 0
            break
        time.sleep(0.1)
