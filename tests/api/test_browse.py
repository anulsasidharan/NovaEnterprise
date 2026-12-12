"""
Phase 4 Browse API tests — covers P4-2.

Functional requirements exercised:
  F-BROWSE-1   GET /api/v1/customers returns a list with total
  F-BROWSE-2   Customer tier filter works
  F-BROWSE-3   GET /api/v1/customers/{id} returns 200 for known ID
  F-BROWSE-4   GET /api/v1/customers/{id} returns 404 for unknown ID
  F-BROWSE-5   Unauthenticated browse request → 401
  F-BROWSE-6   viewer role can access browse endpoints
  F-BROWSE-7   GET /api/v1/incidents returns list; service/severity/status filters work
  F-BROWSE-8   GET /api/v1/incidents/{id} returns 200 / 404
  F-BROWSE-9   GET /api/v1/decisions returns list; decision_type filter works
  F-BROWSE-10  GET /api/v1/decisions/{id} returns 200 / 404
  F-BROWSE-11  GET /api/v1/graph/entities returns list; label filter works
  F-BROWSE-12  GET /api/v1/graph/entities/{id} returns entity with neighbors
  F-BROWSE-13  GET /api/v1/graph/entities/{id} returns 404 for unknown ID
  F-BROWSE-14  Pagination (skip + limit) works on list endpoints
"""
import pytest


# ── Auth guard ────────────────────────────────────────────────────────────────

def test_customers_unauthenticated_401(client):
    resp = client.get("/api/v1/customers")
    assert resp.status_code == 401


def test_incidents_unauthenticated_401(client):
    resp = client.get("/api/v1/incidents")
    assert resp.status_code == 401


def test_decisions_unauthenticated_401(client):
    resp = client.get("/api/v1/decisions")
    assert resp.status_code == 401


def test_graph_entities_unauthenticated_401(client):
    resp = client.get("/api/v1/graph/entities")
    assert resp.status_code == 401


# ── Customers ─────────────────────────────────────────────────────────────────

def test_list_customers_viewer(client, viewer_token):
    resp = client.get("/api/v1/customers", headers={"Authorization": f"Bearer {viewer_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body
    assert "total" in body
    assert body["total"] == 10
    assert len(body["items"]) == 10


def test_list_customers_tier_filter(client, viewer_token):
    resp = client.get(
        "/api/v1/customers?tier=enterprise",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 3
    assert all(item["tier"] == "enterprise" for item in body["items"])


def test_list_customers_tier_smb(client, viewer_token):
    resp = client.get(
        "/api/v1/customers?tier=smb",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["total"] == 3


def test_get_customer_by_id(client, analyst_token):
    resp = client.get(
        "/api/v1/customers/cust-001",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "cust-001"
    assert body["name"] == "Acme Corp"
    assert body["tier"] == "enterprise"


def test_get_customer_not_found(client, viewer_token):
    resp = client.get(
        "/api/v1/customers/cust-999",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 404


# ── Incidents ─────────────────────────────────────────────────────────────────

def test_list_incidents(client, viewer_token):
    resp = client.get("/api/v1/incidents", headers={"Authorization": f"Bearer {viewer_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 12
    assert len(body["items"]) == 12


def test_incidents_service_filter(client, viewer_token):
    resp = client.get(
        "/api/v1/incidents?service=Payments API",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 3
    assert all(item["service"] == "Payments API" for item in body["items"])


def test_incidents_severity_filter(client, viewer_token):
    resp = client.get(
        "/api/v1/incidents?severity=P1",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    assert all(item["severity"] == "P1" for item in resp.json()["items"])


def test_incidents_status_filter_open(client, viewer_token):
    resp = client.get(
        "/api/v1/incidents?status=open",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 1
    assert all(item["status"] == "open" for item in body["items"])


def test_get_incident_by_id(client, analyst_token):
    resp = client.get(
        "/api/v1/incidents/inc-001",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "inc-001"
    assert body["severity"] == "P1"
    assert "cust-001" in body["impacted_customers"]


def test_get_incident_not_found(client, viewer_token):
    resp = client.get(
        "/api/v1/incidents/inc-999",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 404


# ── Decisions ─────────────────────────────────────────────────────────────────

def test_list_decisions(client, viewer_token):
    resp = client.get("/api/v1/decisions", headers={"Authorization": f"Bearer {viewer_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 10
    assert len(body["items"]) == 10


def test_decisions_adr_filter(client, viewer_token):
    resp = client.get(
        "/api/v1/decisions?decision_type=adr",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 8
    assert all(item["decision_type"] == "adr" for item in body["items"])


def test_decisions_postmortem_filter(client, viewer_token):
    resp = client.get(
        "/api/v1/decisions?decision_type=postmortem",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["total"] == 2


def test_get_decision_by_id(client, analyst_token):
    resp = client.get(
        "/api/v1/decisions/adr-001",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "adr-001"
    assert body["decision_type"] == "adr"


def test_get_decision_not_found(client, viewer_token):
    resp = client.get(
        "/api/v1/decisions/adr-999",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 404


# ── Graph entities ────────────────────────────────────────────────────────────

def test_list_graph_entities(client, viewer_token):
    resp = client.get(
        "/api/v1/graph/entities",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 10
    assert len(body["items"]) >= 10


def test_graph_entities_label_filter_service(client, viewer_token):
    resp = client.get(
        "/api/v1/graph/entities?label=Service",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 8
    assert all(item["label"] == "Service" for item in body["items"])


def test_graph_entities_label_filter_team(client, viewer_token):
    resp = client.get(
        "/api/v1/graph/entities?label=Team",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["total"] == 6


def test_get_graph_entity_with_neighbors(client, analyst_token):
    resp = client.get(
        "/api/v1/graph/entities/svc-payments",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "svc-payments"
    assert body["label"] == "Service"
    assert "neighbors" in body
    assert len(body["neighbors"]) >= 1


def test_get_graph_entity_not_found(client, viewer_token):
    resp = client.get(
        "/api/v1/graph/entities/svc-unknown",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 404


# ── Pagination ────────────────────────────────────────────────────────────────

def test_pagination_skip_limit(client, viewer_token):
    resp_all = client.get(
        "/api/v1/customers",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    total = resp_all.json()["total"]

    resp_page = client.get(
        "/api/v1/customers?skip=0&limit=3",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp_page.status_code == 200
    body = resp_page.json()
    assert len(body["items"]) == 3
    assert body["total"] == total


def test_pagination_second_page(client, viewer_token):
    resp1 = client.get(
        "/api/v1/customers?skip=0&limit=5",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    resp2 = client.get(
        "/api/v1/customers?skip=5&limit=5",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    ids1 = {item["id"] for item in resp1.json()["items"]}
    ids2 = {item["id"] for item in resp2.json()["items"]}
    assert ids1.isdisjoint(ids2), "Pages must not overlap"
