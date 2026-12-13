"""Shared Pydantic schemas. Field names follow docs/API_CONTRACT.md."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["admin", "analyst", "viewer"]
Strategy = Literal["vector", "sql", "graph", "hybrid", "keyword"]
Complexity = Literal["simple", "moderate", "complex"]
SessionStatus = Literal["running", "completed", "failed", "needs_clarification"]
SourceType = Literal["document", "sql", "graph"]
NodeLabel = Literal["Customer", "Service", "Team", "Employee", "Incident", "Decision", "Project", "Document"]
DocType = Literal[
    "policy", "meeting_notes", "architecture_decision", "runbook", "report", "contract", "other"
]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class User(BaseModel):
    id: str
    email: str
    full_name: str
    role: Role
    department: str | None = None


class DemoLoginRequest(BaseModel):
    email: str | None = None
    role: Role = "analyst"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: User


# ---------------------------------------------------------------- evidence / citations


class Evidence(BaseModel):
    """One retrievable, citable piece of evidence (document chunk, SQL rows or a graph path)."""

    id: str
    source_type: SourceType
    title: str
    snippet: str
    score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)
    document_id: str | None = None
    chunk_id: str | None = None


class Citation(BaseModel):
    id: str
    evidence_id: str
    label: str  # "1", "2", ... matches [n] markers in the answer text
    source_type: SourceType
    title: str
    locator: str


class GraphNode(BaseModel):
    id: str
    label: str
    properties: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    type: str
    properties: dict[str, Any] = Field(default_factory=dict)


class GraphPath(BaseModel):
    nodes: list[GraphNode] = Field(default_factory=list)
    relationships: list[GraphEdge] = Field(default_factory=list)


# ---------------------------------------------------------------- domain


class Customer(ORMModel):
    id: str
    name: str
    industry: str
    tier: str
    region: str
    arr: float
    status: str
    since: datetime | None = None


class Service(ORMModel):
    id: str
    name: str
    slug: str
    description: str
    tier: str
    owning_team_id: str | None = None
    status: str


class Team(ORMModel):
    id: str
    name: str
    lead_employee_id: str | None = None
    member_count: int
    focus: str


class Employee(ORMModel):
    id: str
    name: str
    title: str
    team_id: str | None = None
    email: str


class Incident(ORMModel):
    id: str
    incident_number: str
    title: str
    severity: str
    service_id: str
    started_at: datetime
    resolved_at: datetime | None = None
    root_cause: str
    impact_summary: str
    status: str


class Decision(ORMModel):
    id: str
    decision_number: str
    title: str
    status: str
    decided_at: datetime | None = None
    summary: str
    rationale: str
    owner_team_id: str | None = None


class Project(ORMModel):
    id: str
    name: str
    status: str
    team_id: str | None = None
    service_ids: list[str] = Field(default_factory=list)
    start_date: datetime | None = None
    target_date: datetime | None = None
    summary: str


class Ticket(ORMModel):
    id: str
    ticket_number: str
    customer_id: str
    subject: str
    status: str
    created_at: datetime


class Document(ORMModel):
    id: str
    slug: str
    title: str
    doc_type: str
    source: str
    owner_team: str | None = None
    created_at: datetime
    updated_at: datetime
    chunk_count: int
    status: str
    injection_flagged: bool


class DocumentChunkOut(BaseModel):
    id: str
    index: int
    text: str
    token_count: int


class EntityOut(BaseModel):
    name: str
    type: str


class RelationshipOut(BaseModel):
    source: str
    type: str
    target: str


class DocumentDetail(Document):
    content: str
    chunks: list[DocumentChunkOut] = Field(default_factory=list)
    entities: list[EntityOut] = Field(default_factory=list)
    relationships: list[RelationshipOut] = Field(default_factory=list)


class CustomerDetail(Customer):
    services: list[Service] = Field(default_factory=list)
    incidents: list[Incident] = Field(default_factory=list)
    tickets: list[Ticket] = Field(default_factory=list)
    documents: list[Document] = Field(default_factory=list)


class IncidentDetail(Incident):
    service: Service | None = None
    impacted_customers: list[Customer] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    owning_team: Team | None = None


class DecisionDetail(Decision):
    incidents: list[Incident] = Field(default_factory=list)
    services: list[Service] = Field(default_factory=list)
    document: Document | None = None


# ---------------------------------------------------------------- misc


class MemoryItem(BaseModel):
    id: str
    scope: Literal["user", "conversation", "organizational", "research"]
    content: str
    created_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ApprovalRequestOut(ORMModel):
    id: str
    action: str
    payload: dict[str, Any] = Field(default_factory=dict)
    reason: str
    requested_by: str
    status: str
    created_at: datetime
    decided_at: datetime | None = None
    decided_by: str | None = None
    decision_note: str | None = None


class ApprovalDecision(BaseModel):
    note: str | None = None


class AuditLogOut(ORMModel):
    id: str
    actor: str
    actor_type: str
    action: str
    resource_type: str
    resource_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditLogOut]
    total: int


class Page(BaseModel):
    items: list[Any]
    total: int
    page: int = 1
    page_size: int = 20


class AgentInfo(BaseModel):
    name: str
    role: str
    description: str
    tools: list[str] = Field(default_factory=list)
    last_run_at: datetime | None = None
    runs: int = 0
    avg_duration_ms: float = 0.0


class CypherQueryRequest(BaseModel):
    cypher: str = Field(min_length=5, max_length=2000)


class CypherQueryResponse(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    paths: list[GraphPath] = Field(default_factory=list)


class FeedbackRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)
