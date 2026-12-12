"""
Graph store protocol, in-memory adapter, and typed traversals — Phase 6 (P6-3).

GraphStoreService   Protocol every adapter must implement.
InMemoryGraphStore  Pure-Python dict/list store seeded with NovaEnterprise entities.
                    Works offline (GRAPH_STORE=memory, the default).

IMPORTANT: Graph access goes through **typed traversals** that also return their
equivalent Cypher query string.  Free-form LLM-generated Cypher is NEVER executed
(CLAUDE.md invariant 2).  Each traversal is a named Python method with fixed
parameters, and corresponds to one typed Cypher template.

Typed traversals (supporting the canonical question):
  get_service_customers(service_name)   → customers impacted via incidents
  get_service_owners(service_name)      → teams that own a service
  get_service_incidents(service_name)   → incidents affecting a service
  get_related_decisions(service_name)   → ADRs/postmortems linked to a service

All traversals return (list[Evidence], cypher_str).
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from backend.app.schemas.common import Evidence, SourceTypeEnum

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Graph data types
# ---------------------------------------------------------------------------

@dataclass
class GraphNode:
    id: str
    label: str           # Service | Team | Customer | Incident | Decision | Employee
    name: str
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass
class GraphEdge:
    from_id: str
    relation: str        # OWNED_BY | AFFECTS | IMPACTED | HAS_DECISION | WORKS_ON
    to_id: str


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------

@runtime_checkable
class GraphStoreService(Protocol):
    def get_node(self, node_id: str) -> GraphNode | None: ...
    def get_nodes_by_label(self, label: str) -> list[GraphNode]: ...
    def get_service_customers(self, service_name: str) -> tuple[list[Evidence], str]: ...
    def get_service_owners(self, service_name: str) -> tuple[list[Evidence], str]: ...
    def get_service_incidents(self, service_name: str) -> tuple[list[Evidence], str]: ...
    def get_related_decisions(self, service_name: str) -> tuple[list[Evidence], str]: ...
    def stats(self) -> dict: ...


# ---------------------------------------------------------------------------
# Seed data — matches browse.py exactly
# ---------------------------------------------------------------------------

def _build_seed_nodes() -> list[GraphNode]:
    nodes: list[GraphNode] = [
        # Teams
        GraphNode("team-payments",    "Team",     "Payments Team",         {"slack": "#team-payments"}),
        GraphNode("team-identity",    "Team",     "Identity Team",         {"slack": "#team-identity"}),
        GraphNode("team-data",        "Team",     "Data Team",             {"slack": "#team-data"}),
        GraphNode("team-platform",    "Team",     "Platform Team",         {"slack": "#team-platform"}),
        GraphNode("team-frontend",    "Team",     "Frontend Team",         {"slack": "#team-frontend"}),
        GraphNode("team-security",    "Team",     "Security Team",         {"slack": "#team-security"}),

        # Services
        GraphNode("svc-payments",     "Service",  "Payments API",          {"status": "active", "owner_team_id": "team-payments"}),
        GraphNode("svc-identity",     "Service",  "Identity Service",      {"status": "active", "owner_team_id": "team-identity"}),
        GraphNode("svc-datapipeline", "Service",  "Data Pipeline",         {"status": "active", "owner_team_id": "team-data"}),
        GraphNode("svc-analytics",    "Service",  "Analytics Dashboard",   {"status": "active", "owner_team_id": "team-data"}),
        GraphNode("svc-notification", "Service",  "Notification Service",  {"status": "active", "owner_team_id": "team-platform"}),
        GraphNode("svc-billing",      "Service",  "Billing Engine",        {"status": "active", "owner_team_id": "team-payments"}),
        GraphNode("svc-portal",       "Service",  "Customer Portal",       {"status": "active", "owner_team_id": "team-frontend"}),
        GraphNode("svc-search",       "Service",  "Search Service",        {"status": "active", "owner_team_id": "team-data"}),

        # Customers
        GraphNode("cust-001", "Customer", "Acme Corp",            {"tier": "enterprise",  "industry": "Financial Services"}),
        GraphNode("cust-002", "Customer", "TechNova Solutions",   {"tier": "enterprise",  "industry": "Technology"}),
        GraphNode("cust-003", "Customer", "GlobalRetail Group",   {"tier": "enterprise",  "industry": "Retail"}),
        GraphNode("cust-004", "Customer", "MidCo Industries",     {"tier": "mid-market",  "industry": "Manufacturing"}),
        GraphNode("cust-005", "Customer", "DataSight Inc",        {"tier": "mid-market",  "industry": "Analytics"}),
        GraphNode("cust-006", "Customer", "CloudBridge LLC",      {"tier": "mid-market",  "industry": "Cloud Services"}),
        GraphNode("cust-007", "Customer", "QuickTrade",           {"tier": "mid-market",  "industry": "E-commerce"}),
        GraphNode("cust-008", "Customer", "StartSpark",           {"tier": "smb",         "industry": "Technology"}),
        GraphNode("cust-009", "Customer", "LocalFirst Bank",      {"tier": "smb",         "industry": "Financial Services"}),
        GraphNode("cust-010", "Customer", "GreenLeaf Media",      {"tier": "smb",         "industry": "Media"}),

        # Incidents
        GraphNode("inc-001", "Incident", "Payments API latency spike (Q4 2023)",          {"severity": "P1", "status": "resolved", "quarter": "Q4-2023"}),
        GraphNode("inc-002", "Incident", "Identity Service auth failures (Q4 2023)",      {"severity": "P2", "status": "resolved", "quarter": "Q4-2023"}),
        GraphNode("inc-003", "Incident", "Data Pipeline backfill timeout (Q4 2023)",      {"severity": "P2", "status": "resolved", "quarter": "Q4-2023"}),
        GraphNode("inc-004", "Incident", "Payments API outage (Q1 2024)",                 {"severity": "P1", "status": "resolved", "quarter": "Q1-2024"}),
        GraphNode("inc-005", "Incident", "Notification Service queue saturation (Q1 2024)",{"severity": "P2", "status": "resolved", "quarter": "Q1-2024"}),
        GraphNode("inc-006", "Incident", "Billing Engine invoice generation error (Q1 2024)",{"severity": "P3", "status": "resolved","quarter": "Q1-2024"}),
        GraphNode("inc-007", "Incident", "Analytics Dashboard cold-start failure (Q2 2024)",{"severity": "P3", "status": "resolved","quarter": "Q2-2024"}),
        GraphNode("inc-008", "Incident", "Payments API rate-limiter misconfiguration (Q2 2024)",{"severity": "P2", "status": "resolved","quarter": "Q2-2024"}),
        GraphNode("inc-009", "Incident", "Search Service index rebuild crash (Q2 2024)",   {"severity": "P2", "status": "resolved", "quarter": "Q2-2024"}),
        GraphNode("inc-010", "Incident", "Identity Service token expiry bug (Q3 2024)",   {"severity": "P1", "status": "resolved", "quarter": "Q3-2024"}),
        GraphNode("inc-011", "Incident", "Customer Portal 502 storm (Q3 2024)",           {"severity": "P2", "status": "resolved", "quarter": "Q3-2024"}),
        GraphNode("inc-012", "Incident", "Data Pipeline schema migration failure (Q3 2024)",{"severity": "P2", "status": "open",   "quarter": "Q3-2024"}),

        # Decisions — 8 ADRs + 4 postmortems = but we track them all as Decision
        GraphNode("adr-001", "Decision", "Adopt async task processing for research workflow",      {"type": "adr"}),
        GraphNode("adr-002", "Decision", "JWT (HS256) for stateless authentication",               {"type": "adr"}),
        GraphNode("adr-003", "Decision", "In-memory graph store with Neo4j production adapter",    {"type": "adr"}),
        GraphNode("adr-004", "Decision", "Hybrid retrieval: semantic + BM25 + RRF",                {"type": "adr"}),
        GraphNode("adr-005", "Decision", "Redis sliding-window rate limiting",                      {"type": "adr"}),
        GraphNode("adr-006", "Decision", "SQLite for development, PostgreSQL for production",       {"type": "adr"}),
        GraphNode("adr-007", "Decision", "Circuit breakers on all external API calls",             {"type": "adr"}),
        GraphNode("adr-008", "Decision", "Prompt injection detection and document content wrapping",{"type": "adr"}),
        GraphNode("pm-001",  "Decision", "Payments API Q4 2023 latency spike postmortem",          {"type": "postmortem"}),
        GraphNode("pm-002",  "Decision", "Payments API Q1 2024 outage postmortem",                 {"type": "postmortem"}),
        GraphNode("pm-003",  "Decision", "Identity Service Q3 2024 token expiry postmortem",       {"type": "postmortem"}),
        GraphNode("pm-004",  "Decision", "Data Pipeline Q3 2024 schema migration postmortem",      {"type": "postmortem"}),

        # Employees — 20 (3-4 per team)
        GraphNode("emp-001", "Employee", "Alex Chen",       {"team": "team-payments",  "role": "Staff Engineer"}),
        GraphNode("emp-002", "Employee", "Priya Nair",      {"team": "team-payments",  "role": "Senior Engineer"}),
        GraphNode("emp-003", "Employee", "Jordan Smith",    {"team": "team-payments",  "role": "Engineer"}),
        GraphNode("emp-004", "Employee", "Sam Patel",       {"team": "team-payments",  "role": "Engineering Manager"}),
        GraphNode("emp-005", "Employee", "Maya Rodriguez",  {"team": "team-identity",  "role": "Staff Engineer"}),
        GraphNode("emp-006", "Employee", "Chris Lee",       {"team": "team-identity",  "role": "Senior Engineer"}),
        GraphNode("emp-007", "Employee", "Taylor Kim",      {"team": "team-identity",  "role": "Engineer"}),
        GraphNode("emp-008", "Employee", "River Johnson",   {"team": "team-data",      "role": "Staff Engineer"}),
        GraphNode("emp-009", "Employee", "Amara Osei",      {"team": "team-data",      "role": "Senior Engineer"}),
        GraphNode("emp-010", "Employee", "Ben Nguyen",      {"team": "team-data",      "role": "Engineer"}),
        GraphNode("emp-011", "Employee", "Sofia Martinez",  {"team": "team-data",      "role": "Data Architect"}),
        GraphNode("emp-012", "Employee", "Liam O'Brien",    {"team": "team-platform",  "role": "Staff Engineer"}),
        GraphNode("emp-013", "Employee", "Zoe Wilson",      {"team": "team-platform",  "role": "Senior Engineer"}),
        GraphNode("emp-014", "Employee", "Noah Davis",      {"team": "team-platform",  "role": "Engineer"}),
        GraphNode("emp-015", "Employee", "Emma Brown",      {"team": "team-frontend",  "role": "Senior Engineer"}),
        GraphNode("emp-016", "Employee", "Oliver Taylor",   {"team": "team-frontend",  "role": "Engineer"}),
        GraphNode("emp-017", "Employee", "Ava Anderson",    {"team": "team-frontend",  "role": "Engineer"}),
        GraphNode("emp-018", "Employee", "Ethan Thomas",    {"team": "team-security",  "role": "Security Lead"}),
        GraphNode("emp-019", "Employee", "Isla Jackson",    {"team": "team-security",  "role": "Security Engineer"}),
        GraphNode("emp-020", "Employee", "Caden White",     {"team": "team-security",  "role": "Security Engineer"}),

        # Projects — 6
        GraphNode("proj-001", "Project", "Payments API Reliability Initiative",   {"status": "active",   "quarter": "Q4-2023"}),
        GraphNode("proj-002", "Project", "Identity Service Hardening",             {"status": "active",   "quarter": "Q1-2024"}),
        GraphNode("proj-003", "Project", "Data Pipeline Schema Migration",         {"status": "in-progress", "quarter": "Q3-2024"}),
        GraphNode("proj-004", "Project", "Research Platform RAG Pipeline",         {"status": "active",   "quarter": "Q2-2024"}),
        GraphNode("proj-005", "Project", "Observability Uplift",                   {"status": "planned",  "quarter": "Q4-2024"}),
        GraphNode("proj-006", "Project", "Customer Portal Performance Overhaul",   {"status": "planned",  "quarter": "Q4-2024"}),

        # Tickets — 15
        GraphNode("tkt-001", "Ticket", "Increase Payments API connection pool size",      {"priority": "P1", "status": "done"}),
        GraphNode("tkt-002", "Ticket", "Add circuit breaker to Payments API",             {"priority": "P1", "status": "done"}),
        GraphNode("tkt-003", "Ticket", "Load test Payments API before Q4 peak",           {"priority": "P2", "status": "done"}),
        GraphNode("tkt-004", "Ticket", "Implement canary deployments for Payments API",   {"priority": "P1", "status": "done"}),
        GraphNode("tkt-005", "Ticket", "Add rollback automation to deploy pipeline",      {"priority": "P1", "status": "done"}),
        GraphNode("tkt-006", "Ticket", "Reduce Identity Service token lifetime to 15 min",{"priority": "P2", "status": "done"}),
        GraphNode("tkt-007", "Ticket", "Implement circuit breaker for Identity Service",  {"priority": "P2", "status": "in-progress"}),
        GraphNode("tkt-008", "Ticket", "Review Data Pipeline schema migration process",   {"priority": "P2", "status": "in-progress"}),
        GraphNode("tkt-009", "Ticket", "Add blue-green support to Data Pipeline deploys", {"priority": "P2", "status": "planned"}),
        GraphNode("tkt-010", "Ticket", "Config script bounds-checking for rate limits",   {"priority": "P2", "status": "done"}),
        GraphNode("tkt-011", "Ticket", "Add X-Request-ID to all service responses",       {"priority": "P3", "status": "done"}),
        GraphNode("tkt-012", "Ticket", "Implement SLO-based alerting for all services",   {"priority": "P2", "status": "in-progress"}),
        GraphNode("tkt-013", "Ticket", "Customer Portal load test before holiday season", {"priority": "P2", "status": "planned"}),
        GraphNode("tkt-014", "Ticket", "Automate smoke tests after deployment",           {"priority": "P2", "status": "in-progress"}),
        GraphNode("tkt-015", "Ticket", "Audit log alert on rate-limit configuration change",{"priority": "P3", "status": "planned"}),
    ]
    return nodes


def _build_seed_edges() -> list[GraphEdge]:
    edges: list[GraphEdge] = [
        # Service -[:OWNED_BY]-> Team
        GraphEdge("svc-payments",     "OWNED_BY", "team-payments"),
        GraphEdge("svc-identity",     "OWNED_BY", "team-identity"),
        GraphEdge("svc-datapipeline", "OWNED_BY", "team-data"),
        GraphEdge("svc-analytics",    "OWNED_BY", "team-data"),
        GraphEdge("svc-notification", "OWNED_BY", "team-platform"),
        GraphEdge("svc-billing",      "OWNED_BY", "team-payments"),
        GraphEdge("svc-portal",       "OWNED_BY", "team-frontend"),
        GraphEdge("svc-search",       "OWNED_BY", "team-data"),

        # Incident -[:AFFECTS]-> Service
        GraphEdge("inc-001", "AFFECTS", "svc-payments"),
        GraphEdge("inc-002", "AFFECTS", "svc-identity"),
        GraphEdge("inc-003", "AFFECTS", "svc-datapipeline"),
        GraphEdge("inc-004", "AFFECTS", "svc-payments"),
        GraphEdge("inc-005", "AFFECTS", "svc-notification"),
        GraphEdge("inc-006", "AFFECTS", "svc-billing"),
        GraphEdge("inc-007", "AFFECTS", "svc-analytics"),
        GraphEdge("inc-008", "AFFECTS", "svc-payments"),
        GraphEdge("inc-009", "AFFECTS", "svc-search"),
        GraphEdge("inc-010", "AFFECTS", "svc-identity"),
        GraphEdge("inc-011", "AFFECTS", "svc-portal"),
        GraphEdge("inc-012", "AFFECTS", "svc-datapipeline"),

        # Incident -[:IMPACTED]-> Customer
        GraphEdge("inc-001", "IMPACTED", "cust-001"),
        GraphEdge("inc-001", "IMPACTED", "cust-003"),
        GraphEdge("inc-001", "IMPACTED", "cust-007"),
        GraphEdge("inc-002", "IMPACTED", "cust-002"),
        GraphEdge("inc-002", "IMPACTED", "cust-005"),
        GraphEdge("inc-003", "IMPACTED", "cust-004"),
        GraphEdge("inc-004", "IMPACTED", "cust-001"),
        GraphEdge("inc-004", "IMPACTED", "cust-002"),
        GraphEdge("inc-004", "IMPACTED", "cust-003"),
        GraphEdge("inc-004", "IMPACTED", "cust-007"),
        GraphEdge("inc-005", "IMPACTED", "cust-006"),
        GraphEdge("inc-005", "IMPACTED", "cust-008"),
        GraphEdge("inc-006", "IMPACTED", "cust-004"),
        GraphEdge("inc-006", "IMPACTED", "cust-009"),
        GraphEdge("inc-008", "IMPACTED", "cust-001"),
        GraphEdge("inc-008", "IMPACTED", "cust-002"),
        GraphEdge("inc-009", "IMPACTED", "cust-005"),
        GraphEdge("inc-009", "IMPACTED", "cust-010"),
        GraphEdge("inc-010", "IMPACTED", "cust-001"),
        GraphEdge("inc-010", "IMPACTED", "cust-002"),
        GraphEdge("inc-010", "IMPACTED", "cust-003"),
        GraphEdge("inc-011", "IMPACTED", "cust-006"),
        GraphEdge("inc-011", "IMPACTED", "cust-007"),
        GraphEdge("inc-011", "IMPACTED", "cust-008"),
        GraphEdge("inc-012", "IMPACTED", "cust-004"),
        GraphEdge("inc-012", "IMPACTED", "cust-005"),

        # Service -[:HAS_DECISION]-> Decision
        GraphEdge("svc-payments",     "HAS_DECISION", "adr-007"),
        GraphEdge("svc-payments",     "HAS_DECISION", "pm-001"),
        GraphEdge("svc-payments",     "HAS_DECISION", "pm-002"),
        GraphEdge("svc-identity",     "HAS_DECISION", "adr-002"),
        GraphEdge("svc-identity",     "HAS_DECISION", "pm-003"),
        GraphEdge("svc-datapipeline", "HAS_DECISION", "pm-004"),
        GraphEdge("svc-billing",      "HAS_DECISION", "adr-007"),

        # Employee -[:WORKS_FOR]-> Team
        GraphEdge("emp-001", "WORKS_FOR", "team-payments"),
        GraphEdge("emp-002", "WORKS_FOR", "team-payments"),
        GraphEdge("emp-003", "WORKS_FOR", "team-payments"),
        GraphEdge("emp-004", "WORKS_FOR", "team-payments"),
        GraphEdge("emp-005", "WORKS_FOR", "team-identity"),
        GraphEdge("emp-006", "WORKS_FOR", "team-identity"),
        GraphEdge("emp-007", "WORKS_FOR", "team-identity"),
        GraphEdge("emp-008", "WORKS_FOR", "team-data"),
        GraphEdge("emp-009", "WORKS_FOR", "team-data"),
        GraphEdge("emp-010", "WORKS_FOR", "team-data"),
        GraphEdge("emp-011", "WORKS_FOR", "team-data"),
        GraphEdge("emp-012", "WORKS_FOR", "team-platform"),
        GraphEdge("emp-013", "WORKS_FOR", "team-platform"),
        GraphEdge("emp-014", "WORKS_FOR", "team-platform"),
        GraphEdge("emp-015", "WORKS_FOR", "team-frontend"),
        GraphEdge("emp-016", "WORKS_FOR", "team-frontend"),
        GraphEdge("emp-017", "WORKS_FOR", "team-frontend"),
        GraphEdge("emp-018", "WORKS_FOR", "team-security"),
        GraphEdge("emp-019", "WORKS_FOR", "team-security"),
        GraphEdge("emp-020", "WORKS_FOR", "team-security"),

        # Employee -[:RESPONDED_TO]-> Incident (on-call engineers)
        GraphEdge("emp-001", "RESPONDED_TO", "inc-001"),
        GraphEdge("emp-002", "RESPONDED_TO", "inc-001"),
        GraphEdge("emp-001", "RESPONDED_TO", "inc-004"),
        GraphEdge("emp-003", "RESPONDED_TO", "inc-004"),
        GraphEdge("emp-001", "RESPONDED_TO", "inc-008"),
        GraphEdge("emp-005", "RESPONDED_TO", "inc-002"),
        GraphEdge("emp-006", "RESPONDED_TO", "inc-002"),
        GraphEdge("emp-005", "RESPONDED_TO", "inc-010"),
        GraphEdge("emp-007", "RESPONDED_TO", "inc-010"),
        GraphEdge("emp-008", "RESPONDED_TO", "inc-003"),
        GraphEdge("emp-009", "RESPONDED_TO", "inc-012"),
        GraphEdge("emp-012", "RESPONDED_TO", "inc-005"),
        GraphEdge("emp-015", "RESPONDED_TO", "inc-011"),

        # Project -[:INVOLVES]-> Service
        GraphEdge("proj-001", "INVOLVES", "svc-payments"),
        GraphEdge("proj-001", "INVOLVES", "svc-billing"),
        GraphEdge("proj-002", "INVOLVES", "svc-identity"),
        GraphEdge("proj-003", "INVOLVES", "svc-datapipeline"),
        GraphEdge("proj-004", "INVOLVES", "svc-payments"),
        GraphEdge("proj-004", "INVOLVES", "svc-identity"),
        GraphEdge("proj-004", "INVOLVES", "svc-datapipeline"),
        GraphEdge("proj-005", "INVOLVES", "svc-payments"),
        GraphEdge("proj-005", "INVOLVES", "svc-identity"),
        GraphEdge("proj-005", "INVOLVES", "svc-datapipeline"),
        GraphEdge("proj-005", "INVOLVES", "svc-analytics"),
        GraphEdge("proj-006", "INVOLVES", "svc-portal"),

        # Project -[:OWNED_BY]-> Team
        GraphEdge("proj-001", "OWNED_BY", "team-payments"),
        GraphEdge("proj-002", "OWNED_BY", "team-identity"),
        GraphEdge("proj-003", "OWNED_BY", "team-data"),
        GraphEdge("proj-004", "OWNED_BY", "team-platform"),
        GraphEdge("proj-005", "OWNED_BY", "team-platform"),
        GraphEdge("proj-006", "OWNED_BY", "team-frontend"),

        # Ticket -[:RELATES_TO]-> Incident
        GraphEdge("tkt-001", "RELATES_TO", "inc-001"),
        GraphEdge("tkt-002", "RELATES_TO", "inc-001"),
        GraphEdge("tkt-003", "RELATES_TO", "inc-001"),
        GraphEdge("tkt-004", "RELATES_TO", "inc-004"),
        GraphEdge("tkt-005", "RELATES_TO", "inc-004"),
        GraphEdge("tkt-006", "RELATES_TO", "inc-010"),
        GraphEdge("tkt-007", "RELATES_TO", "inc-002"),
        GraphEdge("tkt-008", "RELATES_TO", "inc-012"),
        GraphEdge("tkt-009", "RELATES_TO", "inc-003"),
        GraphEdge("tkt-010", "RELATES_TO", "inc-008"),
        GraphEdge("tkt-011", "RELATES_TO", "inc-001"),
        GraphEdge("tkt-012", "RELATES_TO", "inc-010"),
        GraphEdge("tkt-013", "RELATES_TO", "inc-011"),
        GraphEdge("tkt-014", "RELATES_TO", "inc-004"),
        GraphEdge("tkt-015", "RELATES_TO", "inc-008"),

        # Ticket -[:ASSIGNED_TO]-> Employee
        GraphEdge("tkt-001", "ASSIGNED_TO", "emp-001"),
        GraphEdge("tkt-002", "ASSIGNED_TO", "emp-002"),
        GraphEdge("tkt-003", "ASSIGNED_TO", "emp-003"),
        GraphEdge("tkt-004", "ASSIGNED_TO", "emp-004"),
        GraphEdge("tkt-005", "ASSIGNED_TO", "emp-004"),
        GraphEdge("tkt-006", "ASSIGNED_TO", "emp-005"),
        GraphEdge("tkt-007", "ASSIGNED_TO", "emp-006"),
        GraphEdge("tkt-008", "ASSIGNED_TO", "emp-008"),
        GraphEdge("tkt-009", "ASSIGNED_TO", "emp-009"),
        GraphEdge("tkt-010", "ASSIGNED_TO", "emp-001"),
        GraphEdge("tkt-011", "ASSIGNED_TO", "emp-012"),
        GraphEdge("tkt-012", "ASSIGNED_TO", "emp-013"),
        GraphEdge("tkt-013", "ASSIGNED_TO", "emp-015"),
        GraphEdge("tkt-014", "ASSIGNED_TO", "emp-004"),
        GraphEdge("tkt-015", "ASSIGNED_TO", "emp-018"),

        # Service -[:DEPENDS_ON]-> Service
        GraphEdge("svc-billing",   "DEPENDS_ON", "svc-payments"),
        GraphEdge("svc-portal",    "DEPENDS_ON", "svc-identity"),
        GraphEdge("svc-portal",    "DEPENDS_ON", "svc-payments"),
        GraphEdge("svc-analytics", "DEPENDS_ON", "svc-datapipeline"),
        GraphEdge("svc-search",    "DEPENDS_ON", "svc-datapipeline"),
        GraphEdge("svc-notification", "DEPENDS_ON", "svc-identity"),
        GraphEdge("svc-payments",  "DEPENDS_ON", "svc-identity"),

        # Customer -[:USES]-> Service (enterprise customers use most services)
        GraphEdge("cust-001", "USES", "svc-payments"),
        GraphEdge("cust-001", "USES", "svc-identity"),
        GraphEdge("cust-001", "USES", "svc-portal"),
        GraphEdge("cust-001", "USES", "svc-billing"),
        GraphEdge("cust-002", "USES", "svc-payments"),
        GraphEdge("cust-002", "USES", "svc-identity"),
        GraphEdge("cust-002", "USES", "svc-analytics"),
        GraphEdge("cust-003", "USES", "svc-payments"),
        GraphEdge("cust-003", "USES", "svc-portal"),
        GraphEdge("cust-003", "USES", "svc-billing"),
        GraphEdge("cust-004", "USES", "svc-datapipeline"),
        GraphEdge("cust-004", "USES", "svc-billing"),
        GraphEdge("cust-005", "USES", "svc-analytics"),
        GraphEdge("cust-005", "USES", "svc-search"),
        GraphEdge("cust-006", "USES", "svc-notification"),
        GraphEdge("cust-006", "USES", "svc-portal"),
        GraphEdge("cust-007", "USES", "svc-payments"),
        GraphEdge("cust-007", "USES", "svc-portal"),
        GraphEdge("cust-008", "USES", "svc-notification"),
        GraphEdge("cust-009", "USES", "svc-billing"),
        GraphEdge("cust-010", "USES", "svc-search"),
    ]
    return edges


# ---------------------------------------------------------------------------
# In-memory adapter
# ---------------------------------------------------------------------------

class InMemoryGraphStore:
    """
    In-memory graph store seeded with NovaEnterprise entities.

    Storage:
      _nodes: dict[id → GraphNode]
      _edges: list[GraphEdge]

    Graph shape:
      (Incident)-[:AFFECTS]->(Service)-[:OWNED_BY]->(Team)
      (Incident)-[:IMPACTED]->(Customer)
      (Service)-[:HAS_DECISION]->(Decision)
    """

    def __init__(self) -> None:
        self._nodes: dict[str, GraphNode] = {}
        self._edges: list[GraphEdge] = []
        self._seed()

    def _seed(self) -> None:
        for node in _build_seed_nodes():
            self._nodes[node.id] = node
        self._edges.extend(_build_seed_edges())
        logger.info(
            "GraphStore seeded: %d nodes, %d edges",
            len(self._nodes), len(self._edges),
        )

    # ------------------------------------------------------------------
    # Low-level accessors
    # ------------------------------------------------------------------

    def get_node(self, node_id: str) -> GraphNode | None:
        return self._nodes.get(node_id)

    def get_nodes_by_label(self, label: str) -> list[GraphNode]:
        return [n for n in self._nodes.values() if n.label == label]

    def _outgoing(self, from_id: str, relation: str) -> list[GraphNode]:
        """Return all nodes reachable from `from_id` via `relation`."""
        result = []
        for edge in self._edges:
            if edge.from_id == from_id and edge.relation == relation:
                node = self._nodes.get(edge.to_id)
                if node:
                    result.append(node)
        return result

    def _incoming(self, to_id: str, relation: str) -> list[GraphNode]:
        """Return all nodes that have an edge `relation` pointing to `to_id`."""
        result = []
        for edge in self._edges:
            if edge.to_id == to_id and edge.relation == relation:
                node = self._nodes.get(edge.from_id)
                if node:
                    result.append(node)
        return result

    def _find_service(self, service_name: str) -> GraphNode | None:
        """Find a Service node by name (case-insensitive)."""
        name_lower = service_name.lower()
        for node in self._nodes.values():
            if node.label == "Service" and node.name.lower() == name_lower:
                return node
        return None

    # ------------------------------------------------------------------
    # Typed traversals — each returns (list[Evidence], cypher_str)
    # ------------------------------------------------------------------

    def get_service_customers(self, service_name: str) -> tuple[list[Evidence], str]:
        """
        Find all customers impacted by any incident affecting `service_name`.

        Cypher equivalent:
          MATCH (s:Service {name: $service_name})<-[:AFFECTS]-(i:Incident)-[:IMPACTED]->(c:Customer)
          RETURN c, i
        """
        cypher = (
            f"MATCH (s:Service {{name: '{service_name}'}})"
            f"<-[:AFFECTS]-(i:Incident)-[:IMPACTED]->(c:Customer) RETURN c, i"
        )
        svc = self._find_service(service_name)
        if svc is None:
            return [], cypher

        incidents = self._incoming(svc.id, "AFFECTS")
        seen_customers: set[str] = set()
        evidence: list[Evidence] = []

        for inc in incidents:
            customers = self._outgoing(inc.id, "IMPACTED")
            for cust in customers:
                if cust.id in seen_customers:
                    continue
                seen_customers.add(cust.id)
                content = (
                    f"Customer {cust.name} (tier: {cust.properties.get('tier', 'unknown')}) "
                    f"was impacted by incident '{inc.name}' "
                    f"(severity: {inc.properties.get('severity', '?')}, "
                    f"status: {inc.properties.get('status', '?')})."
                )
                evidence.append(Evidence(
                    id=f"ev-graph-{uuid.uuid4().hex[:8]}",
                    source_type=SourceTypeEnum.graph,
                    locator=f"(Service:{svc.id})<-[:AFFECTS]-(Incident:{inc.id})-[:IMPACTED]->(Customer:{cust.id})",
                    content=content,
                    score=1.0,
                    metadata={
                        "customer_id": cust.id,
                        "customer_name": cust.name,
                        "incident_id": inc.id,
                        "service_id": svc.id,
                        "cypher": cypher,
                    },
                ))

        logger.debug("get_service_customers(%s): %d results", service_name, len(evidence))
        return evidence, cypher

    def get_service_owners(self, service_name: str) -> tuple[list[Evidence], str]:
        """
        Find the team(s) that own `service_name`.

        Cypher equivalent:
          MATCH (s:Service {name: $service_name})-[:OWNED_BY]->(t:Team) RETURN t
        """
        cypher = (
            f"MATCH (s:Service {{name: '{service_name}'}})"
            f"-[:OWNED_BY]->(t:Team) RETURN t"
        )
        svc = self._find_service(service_name)
        if svc is None:
            return [], cypher

        teams = self._outgoing(svc.id, "OWNED_BY")
        evidence: list[Evidence] = []
        for team in teams:
            content = (
                f"The {service_name} service is owned by {team.name}. "
                f"Contact: {team.properties.get('slack', 'N/A')}."
            )
            evidence.append(Evidence(
                id=f"ev-graph-{uuid.uuid4().hex[:8]}",
                source_type=SourceTypeEnum.graph,
                locator=f"(Service:{svc.id})-[:OWNED_BY]->(Team:{team.id})",
                content=content,
                score=1.0,
                metadata={
                    "team_id": team.id,
                    "team_name": team.name,
                    "service_id": svc.id,
                    "cypher": cypher,
                },
            ))

        logger.debug("get_service_owners(%s): %d results", service_name, len(evidence))
        return evidence, cypher

    def get_service_incidents(self, service_name: str) -> tuple[list[Evidence], str]:
        """
        Find all incidents that affected `service_name`.

        Cypher equivalent:
          MATCH (i:Incident)-[:AFFECTS]->(s:Service {name: $service_name}) RETURN i
        """
        cypher = (
            f"MATCH (i:Incident)-[:AFFECTS]->"
            f"(s:Service {{name: '{service_name}'}}) RETURN i"
        )
        svc = self._find_service(service_name)
        if svc is None:
            return [], cypher

        incidents = self._incoming(svc.id, "AFFECTS")
        evidence: list[Evidence] = []
        for inc in incidents:
            content = (
                f"Incident '{inc.name}' affected {service_name}. "
                f"Severity: {inc.properties.get('severity', '?')}, "
                f"Status: {inc.properties.get('status', '?')}, "
                f"Quarter: {inc.properties.get('quarter', 'unknown')}."
            )
            evidence.append(Evidence(
                id=f"ev-graph-{uuid.uuid4().hex[:8]}",
                source_type=SourceTypeEnum.graph,
                locator=f"(Incident:{inc.id})-[:AFFECTS]->(Service:{svc.id})",
                content=content,
                score=1.0,
                metadata={
                    "incident_id": inc.id,
                    "incident_name": inc.name,
                    "service_id": svc.id,
                    "quarter": inc.properties.get("quarter"),
                    "cypher": cypher,
                },
            ))

        logger.debug("get_service_incidents(%s): %d results", service_name, len(evidence))
        return evidence, cypher

    def get_related_decisions(self, service_name: str) -> tuple[list[Evidence], str]:
        """
        Find ADRs and postmortems linked to `service_name`.

        Cypher equivalent:
          MATCH (s:Service {name: $service_name})-[:HAS_DECISION]->(d:Decision) RETURN d
        """
        cypher = (
            f"MATCH (s:Service {{name: '{service_name}'}})"
            f"-[:HAS_DECISION]->(d:Decision) RETURN d"
        )
        svc = self._find_service(service_name)
        if svc is None:
            return [], cypher

        decisions = self._outgoing(svc.id, "HAS_DECISION")
        evidence: list[Evidence] = []
        for dec in decisions:
            content = (
                f"Decision '{dec.name}' "
                f"(type: {dec.properties.get('type', 'unknown')}) "
                f"is linked to {service_name}."
            )
            evidence.append(Evidence(
                id=f"ev-graph-{uuid.uuid4().hex[:8]}",
                source_type=SourceTypeEnum.graph,
                locator=f"(Service:{svc.id})-[:HAS_DECISION]->(Decision:{dec.id})",
                content=content,
                score=1.0,
                metadata={
                    "decision_id": dec.id,
                    "decision_type": dec.properties.get("type"),
                    "service_id": svc.id,
                    "cypher": cypher,
                },
            ))

        logger.debug("get_related_decisions(%s): %d results", service_name, len(evidence))
        return evidence, cypher

    def stats(self) -> dict:
        return {
            "backend": "memory",
            "nodes": len(self._nodes),
            "edges": len(self._edges),
            "detail": f"memory ({len(self._nodes)} nodes, {len(self._edges)} edges)",
        }


# ---------------------------------------------------------------------------
# Singleton getter
# ---------------------------------------------------------------------------

_instance: GraphStoreService | None = None


def get_graph_store() -> GraphStoreService:
    """Return the configured graph store (memory or neo4j)."""
    global _instance
    if _instance is not None:
        return _instance

    from backend.app.core.config import get_settings
    backend = get_settings().graph_store.lower()

    if backend == "memory":
        _instance = InMemoryGraphStore()
        return _instance

    if backend == "neo4j":
        raise NotImplementedError(
            "Neo4j adapter is defined in the production adapter layer. "
            "Set GRAPH_STORE=memory for local development."
        )

    raise ValueError(
        f"Unknown graph store backend: '{backend}'. Supported: memory, neo4j"
    )


def reset_graph_store() -> None:
    """Reset the singleton — useful in tests."""
    global _instance
    _instance = None
