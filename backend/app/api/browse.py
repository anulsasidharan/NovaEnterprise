"""
Browse API routes — Phase 4 (P4-2).

Provides read-only access to customers, incidents, decisions, and graph entities.
All routes require at least the viewer role.

Data: in-memory seed records representing the NovaEnterprise fictional universe.
Phase 2 (repository layer + database seeding) will replace these with DB-backed queries;
the HTTP shape, auth enforcement, and query parameters remain unchanged.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from ..core.security import TokenData, require_role
from ..schemas.browse import (
    CustomerListOut,
    CustomerOut,
    DecisionListOut,
    DecisionOut,
    GraphEntityDetail,
    GraphEntityListOut,
    GraphEntityOut,
    IncidentListOut,
    IncidentOut,
)

router = APIRouter(prefix="/api/v1", tags=["browse"])

# ─────────────────────────────────────────────────────────────────────────────
# In-memory seed data (replaced by repository calls in Phase 2 integration)
# ─────────────────────────────────────────────────────────────────────────────

def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


_CUSTOMERS: list[CustomerOut] = [
    CustomerOut(id="cust-001", name="Acme Corp",            tier="enterprise",  industry="Financial Services",  contact_email="ops@acme.com"),
    CustomerOut(id="cust-002", name="TechNova Solutions",   tier="enterprise",  industry="Technology",          contact_email="support@technova.com"),
    CustomerOut(id="cust-003", name="GlobalRetail Group",   tier="enterprise",  industry="Retail",              contact_email="it@globalretail.com"),
    CustomerOut(id="cust-004", name="MidCo Industries",     tier="mid-market",  industry="Manufacturing",       contact_email="admin@midco.com"),
    CustomerOut(id="cust-005", name="DataSight Inc",        tier="mid-market",  industry="Analytics",           contact_email="info@datasight.com"),
    CustomerOut(id="cust-006", name="CloudBridge LLC",      tier="mid-market",  industry="Cloud Services",      contact_email="hello@cloudbridge.com"),
    CustomerOut(id="cust-007", name="QuickTrade",           tier="mid-market",  industry="E-commerce",          contact_email="ops@quicktrade.com"),
    CustomerOut(id="cust-008", name="StartSpark",           tier="smb",         industry="Technology",          contact_email="team@startspark.io"),
    CustomerOut(id="cust-009", name="LocalFirst Bank",      tier="smb",         industry="Financial Services",  contact_email="tech@localfirstbank.com"),
    CustomerOut(id="cust-010", name="GreenLeaf Media",      tier="smb",         industry="Media",               contact_email="dev@greenleaf.media"),
]

_INCIDENTS: list[IncidentOut] = [
    IncidentOut(id="inc-001", title="Payments API latency spike (Q4 2023)",       service="Payments API",        severity="P1", status="resolved", started_at=_dt("2023-10-15T09:00:00"), resolved_at=_dt("2023-10-15T12:30:00"), impacted_customers=["cust-001","cust-003","cust-007"]),
    IncidentOut(id="inc-002", title="Identity Service auth failures (Q4 2023)",   service="Identity Service",    severity="P2", status="resolved", started_at=_dt("2023-11-02T14:00:00"), resolved_at=_dt("2023-11-02T16:45:00"), impacted_customers=["cust-002","cust-005"]),
    IncidentOut(id="inc-003", title="Data Pipeline backfill timeout (Q4 2023)",   service="Data Pipeline",       severity="P2", status="resolved", started_at=_dt("2023-12-10T03:00:00"), resolved_at=_dt("2023-12-10T09:00:00"), impacted_customers=["cust-004"]),
    IncidentOut(id="inc-004", title="Payments API outage (Q1 2024)",               service="Payments API",        severity="P1", status="resolved", started_at=_dt("2024-01-22T11:00:00"), resolved_at=_dt("2024-01-22T14:00:00"), impacted_customers=["cust-001","cust-002","cust-003","cust-007"]),
    IncidentOut(id="inc-005", title="Notification Service queue saturation (Q1 2024)", service="Notification Service", severity="P2", status="resolved", started_at=_dt("2024-02-14T08:00:00"), resolved_at=_dt("2024-02-14T10:30:00"), impacted_customers=["cust-006","cust-008"]),
    IncidentOut(id="inc-006", title="Billing Engine invoice generation error (Q1 2024)", service="Billing Engine",   severity="P3", status="resolved", started_at=_dt("2024-03-05T15:00:00"), resolved_at=_dt("2024-03-05T16:00:00"), impacted_customers=["cust-004","cust-009"]),
    IncidentOut(id="inc-007", title="Analytics Dashboard cold-start failure (Q2 2024)", service="Analytics Dashboard", severity="P3", status="resolved", started_at=_dt("2024-04-18T07:00:00"), resolved_at=_dt("2024-04-18T08:00:00"), impacted_customers=[]),
    IncidentOut(id="inc-008", title="Payments API rate-limiter misconfiguration (Q2 2024)", service="Payments API",  severity="P2", status="resolved", started_at=_dt("2024-05-30T13:00:00"), resolved_at=_dt("2024-05-30T14:30:00"), impacted_customers=["cust-001","cust-002"]),
    IncidentOut(id="inc-009", title="Search Service index rebuild crash (Q2 2024)", service="Search Service",       severity="P2", status="resolved", started_at=_dt("2024-06-12T23:00:00"), resolved_at=_dt("2024-06-13T02:00:00"), impacted_customers=["cust-005","cust-010"]),
    IncidentOut(id="inc-010", title="Identity Service token expiry bug (Q3 2024)", service="Identity Service",     severity="P1", status="resolved", started_at=_dt("2024-07-08T10:00:00"), resolved_at=_dt("2024-07-08T11:00:00"), impacted_customers=["cust-001","cust-002","cust-003"]),
    IncidentOut(id="inc-011", title="Customer Portal 502 storm (Q3 2024)",         service="Customer Portal",      severity="P2", status="resolved", started_at=_dt("2024-08-20T16:00:00"), resolved_at=_dt("2024-08-20T17:30:00"), impacted_customers=["cust-006","cust-007","cust-008"]),
    IncidentOut(id="inc-012", title="Data Pipeline schema migration failure (Q3 2024)", service="Data Pipeline",   severity="P2", status="open",     started_at=_dt("2024-09-25T22:00:00"), resolved_at=None,                        impacted_customers=["cust-004","cust-005"]),
]

_DECISIONS: list[DecisionOut] = [
    DecisionOut(id="adr-001", title="Adopt async task processing for research workflow",         decision_type="adr",        service="Research Platform", created_at=_dt("2024-06-01T00:00:00"), summary="Use FastAPI BackgroundTasks and schedule a future Celery/SQS migration path."),
    DecisionOut(id="adr-002", title="JWT (HS256) for stateless authentication",                   decision_type="adr",        service="Research Platform", created_at=_dt("2024-06-05T00:00:00"), summary="Stateless JWT tokens allow horizontal scaling without a shared session store."),
    DecisionOut(id="adr-003", title="In-memory graph store with Neo4j production adapter",        decision_type="adr",        service="Research Platform", created_at=_dt("2024-06-10T00:00:00"), summary="Protocol-based graph store; in-memory default keeps `make test` free of Docker."),
    DecisionOut(id="adr-004", title="Hybrid retrieval: semantic + BM25 + RRF + rerank",           decision_type="adr",        service="Research Platform", created_at=_dt("2024-06-15T00:00:00"), summary="Single retrieval strategy cannot cover all sub-question types; routing is determined per sub-question at run time."),
    DecisionOut(id="adr-005", title="Redis sliding-window rate limiting for all API routes",      decision_type="adr",        service="Research Platform", created_at=_dt("2024-06-20T00:00:00"), summary="Shared Redis store enforces rate limit consistently across replicas."),
    DecisionOut(id="adr-006", title="SQLite for development, PostgreSQL for production",          decision_type="adr",        service="Research Platform", created_at=_dt("2024-07-01T00:00:00"), summary="SQLAlchemy abstraction with DATABASE_URL switch; SQLite enables zero-setup local dev."),
    DecisionOut(id="adr-007", title="LangGraph for research workflow orchestration",              decision_type="adr",        service="Research Platform", created_at=_dt("2024-07-10T00:00:00"), summary="StateGraph with 13 named nodes gives an inspectable, testable, bounded pipeline."),
    DecisionOut(id="adr-008", title="Prompt injection detection and document content wrapping",   decision_type="adr",        service="Research Platform", created_at=_dt("2024-07-15T00:00:00"), summary="Untrusted document content is wrapped and scanned; injection attempts are flagged and never obeyed."),
    DecisionOut(id="pm-001",  title="Payments API Q4 2023 latency spike postmortem",              decision_type="postmortem",  service="Payments API",      created_at=_dt("2023-10-20T00:00:00"), summary="Root cause: connection pool exhaustion under Black Friday load. Mitigation: pool size increased; circuit breaker added."),
    DecisionOut(id="pm-002",  title="Payments API Q1 2024 outage postmortem",                     decision_type="postmortem",  service="Payments API",      created_at=_dt("2024-01-28T00:00:00"), summary="Root cause: misconfigured blue-green deploy cutover. Mitigation: canary release adopted; rollback automation added."),
]

_GRAPH_ENTITIES: list[GraphEntityOut] = [
    # Services
    GraphEntityOut(id="svc-payments",     label="Service",  name="Payments API",           properties={"status": "active", "owner_team": "Payments Team"},      neighbor_count=18),
    GraphEntityOut(id="svc-identity",     label="Service",  name="Identity Service",        properties={"status": "active", "owner_team": "Identity Team"},       neighbor_count=14),
    GraphEntityOut(id="svc-datapipeline", label="Service",  name="Data Pipeline",           properties={"status": "active", "owner_team": "Data Team"},           neighbor_count=10),
    GraphEntityOut(id="svc-analytics",    label="Service",  name="Analytics Dashboard",     properties={"status": "active", "owner_team": "Data Team"},           neighbor_count=8),
    GraphEntityOut(id="svc-notification", label="Service",  name="Notification Service",    properties={"status": "active", "owner_team": "Platform Team"},       neighbor_count=7),
    GraphEntityOut(id="svc-billing",      label="Service",  name="Billing Engine",          properties={"status": "active", "owner_team": "Payments Team"},       neighbor_count=9),
    GraphEntityOut(id="svc-portal",       label="Service",  name="Customer Portal",         properties={"status": "active", "owner_team": "Frontend Team"},       neighbor_count=6),
    GraphEntityOut(id="svc-search",       label="Service",  name="Search Service",          properties={"status": "active", "owner_team": "Data Team"},           neighbor_count=5),
    # Teams
    GraphEntityOut(id="team-payments",    label="Team",     name="Payments Team",           properties={"slack": "#team-payments"},  neighbor_count=12),
    GraphEntityOut(id="team-identity",    label="Team",     name="Identity Team",           properties={"slack": "#team-identity"},  neighbor_count=10),
    GraphEntityOut(id="team-data",        label="Team",     name="Data Team",               properties={"slack": "#team-data"},      neighbor_count=11),
    GraphEntityOut(id="team-platform",    label="Team",     name="Platform Team",           properties={"slack": "#team-platform"},  neighbor_count=9),
    GraphEntityOut(id="team-frontend",    label="Team",     name="Frontend Team",           properties={"slack": "#team-frontend"},  neighbor_count=7),
    GraphEntityOut(id="team-security",    label="Team",     name="Security Team",           properties={"slack": "#team-security"},  neighbor_count=8),
    # Customers (abbreviated — full set in _CUSTOMERS)
    GraphEntityOut(id="cust-001",         label="Customer", name="Acme Corp",               properties={"tier": "enterprise"}, neighbor_count=5),
    GraphEntityOut(id="cust-002",         label="Customer", name="TechNova Solutions",      properties={"tier": "enterprise"}, neighbor_count=4),
    GraphEntityOut(id="cust-003",         label="Customer", name="GlobalRetail Group",      properties={"tier": "enterprise"}, neighbor_count=3),
    # Incidents (abbreviated)
    GraphEntityOut(id="inc-001",          label="Incident", name="Payments API Q4 2023 latency", properties={"severity": "P1"}, neighbor_count=4),
    GraphEntityOut(id="inc-004",          label="Incident", name="Payments API Q1 2024 outage",  properties={"severity": "P1"}, neighbor_count=5),
    GraphEntityOut(id="inc-010",          label="Incident", name="Identity Service Q3 2024 bug",  properties={"severity": "P1"}, neighbor_count=3),
]

_GRAPH_ENTITY_INDEX: dict[str, GraphEntityOut] = {e.id: e for e in _GRAPH_ENTITIES}


# ─────────────────────────────────────────────────────────────────────────────
# Customer routes
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/customers", response_model=CustomerListOut, summary="List customers")
async def list_customers(
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    tier: Optional[str] = Query(None, description="Filter by tier: enterprise, mid-market, smb"),
):
    items = _CUSTOMERS
    if tier:
        items = [c for c in items if c.tier == tier]
    return CustomerListOut(items=items[skip : skip + limit], total=len(items))


@router.get("/customers/{customer_id}", response_model=CustomerOut, summary="Get customer by ID")
async def get_customer(
    customer_id: str,
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
):
    for c in _CUSTOMERS:
        if c.id == customer_id:
            return c
    raise HTTPException(status_code=404, detail="Customer not found")


# ─────────────────────────────────────────────────────────────────────────────
# Incident routes
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/incidents", response_model=IncidentListOut, summary="List incidents")
async def list_incidents(
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    service: Optional[str] = Query(None),
    severity: Optional[str] = Query(None, description="P1, P2, or P3"),
    status: Optional[str] = Query(None, description="open or resolved"),
    quarter: Optional[str] = Query(None, description="Q1, Q2, Q3, or Q4"),
):
    items = _INCIDENTS
    if service:
        items = [i for i in items if i.service.lower() == service.lower()]
    if severity:
        items = [i for i in items if i.severity == severity]
    if status:
        items = [i for i in items if i.status == status]
    if quarter:
        _quarter_months = {"Q1": {1, 2, 3}, "Q2": {4, 5, 6}, "Q3": {7, 8, 9}, "Q4": {10, 11, 12}}
        months = _quarter_months.get(quarter.upper(), set())
        items = [i for i in items if i.started_at.month in months]
    return IncidentListOut(items=items[skip : skip + limit], total=len(items))


@router.get("/incidents/{incident_id}", response_model=IncidentOut, summary="Get incident by ID")
async def get_incident(
    incident_id: str,
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
):
    for i in _INCIDENTS:
        if i.id == incident_id:
            return i
    raise HTTPException(status_code=404, detail="Incident not found")


# ─────────────────────────────────────────────────────────────────────────────
# Decision routes
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/decisions", response_model=DecisionListOut, summary="List decisions (ADRs, postmortems)")
async def list_decisions(
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    decision_type: Optional[str] = Query(None, description="adr, postmortem, or policy"),
    service: Optional[str] = Query(None),
):
    items = _DECISIONS
    if decision_type:
        items = [d for d in items if d.decision_type == decision_type]
    if service:
        items = [d for d in items if d.service.lower() == service.lower()]
    return DecisionListOut(items=items[skip : skip + limit], total=len(items))


@router.get("/decisions/{decision_id}", response_model=DecisionOut, summary="Get decision by ID")
async def get_decision(
    decision_id: str,
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
):
    for d in _DECISIONS:
        if d.id == decision_id:
            return d
    raise HTTPException(status_code=404, detail="Decision not found")


# ─────────────────────────────────────────────────────────────────────────────
# Graph entity routes
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/graph/entities", response_model=GraphEntityListOut, summary="List graph entities")
async def list_graph_entities(
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    label: Optional[str] = Query(None, description="Service, Team, Customer, Incident, Employee, Decision"),
):
    items: list[GraphEntityOut] = list(_GRAPH_ENTITIES)
    if label:
        items = [e for e in items if e.label == label]
    return GraphEntityListOut(items=items[skip : skip + limit], total=len(items))


@router.get("/graph/entities/{entity_id}", response_model=GraphEntityDetail, summary="Get entity with neighbors")
async def get_graph_entity(
    entity_id: str,
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
):
    entity = _GRAPH_ENTITY_INDEX.get(entity_id)
    if not entity:
        raise HTTPException(status_code=404, detail="Entity not found")

    # Return direct neighbors based on known relationships in the seed graph
    neighbors = _get_neighbors(entity_id)
    return GraphEntityDetail(**entity.model_dump(), neighbors=neighbors)


def _get_neighbors(entity_id: str) -> list[GraphEntityOut]:
    """Return direct neighbors for the representative seed graph."""
    _adj: dict[str, list[str]] = {
        "svc-payments":     ["team-payments", "inc-001", "inc-004", "inc-008", "cust-001", "cust-002", "cust-003"],
        "svc-identity":     ["team-identity", "inc-002", "inc-010"],
        "svc-datapipeline": ["team-data", "inc-003", "inc-012"],
        "svc-analytics":    ["team-data"],
        "svc-notification": ["team-platform", "inc-005"],
        "svc-billing":      ["team-payments", "inc-006"],
        "svc-portal":       ["team-frontend", "inc-011"],
        "svc-search":       ["team-data", "inc-009"],
        "team-payments":    ["svc-payments", "svc-billing"],
        "team-identity":    ["svc-identity"],
        "team-data":        ["svc-datapipeline", "svc-analytics", "svc-search"],
        "team-platform":    ["svc-notification"],
        "team-frontend":    ["svc-portal"],
        "team-security":    [],
        "inc-001":          ["svc-payments", "cust-001", "cust-003", "cust-007"],
        "inc-004":          ["svc-payments", "cust-001", "cust-002", "cust-003", "cust-007"],
        "inc-010":          ["svc-identity", "cust-001", "cust-002"],
        "cust-001":         ["inc-001", "inc-004", "inc-010"],
        "cust-002":         ["inc-002", "inc-004", "inc-010"],
        "cust-003":         ["inc-001", "inc-004"],
    }
    neighbor_ids = _adj.get(entity_id, [])
    return [_GRAPH_ENTITY_INDEX[nid] for nid in neighbor_ids if nid in _GRAPH_ENTITY_INDEX]
