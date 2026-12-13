"""Research workflow schemas. These are ALSO the structured-output schemas used by
the LLM calls, so what the model produces is exactly what the UI renders."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Citation, Complexity, Evidence, GraphPath, SessionStatus, Strategy


class ResearchOptions(BaseModel):
    max_subquestions: int | None = Field(default=None, ge=1, le=8)
    strategies: list[Strategy] | None = None


class ResearchRequest(BaseModel):
    question: str = Field(min_length=5, max_length=2000)
    conversation_id: str | None = None
    options: ResearchOptions | None = None


class EntityRef(BaseModel):
    name: str
    type: str


class QueryAnalysis(BaseModel):
    intent: str = Field(description="What the user wants to learn, in one sentence")
    entities: list[EntityRef] = Field(default_factory=list, description="Named entities mentioned")
    time_range: str | None = Field(default=None, description="e.g. 'last quarter', 'Q2 2026' or null")
    requires_relationships: bool = Field(description="True if the question links entities to each other")
    requires_aggregation: bool = Field(description="True if counting/summing over records is needed")


class ComplexityAssessment(BaseModel):
    complexity: Complexity
    reason: str = ""


class SubQuestion(BaseModel):
    id: str
    text: str
    strategy: Strategy
    status: Literal["pending", "done", "failed"] = "pending"
    depends_on: list[str] = Field(default_factory=list)


class Decomposition(BaseModel):
    subquestions: list[SubQuestionDraft] = Field(description="Ordered, answerable sub-questions")


class SubQuestionDraft(BaseModel):
    text: str
    strategy: Strategy = Field(
        description="vector for documents, sql for records/aggregation, graph for relationships"
    )


class PlanStep(BaseModel):
    subquestion_id: str
    strategy: Strategy
    reason: str = ""


class RetrievalPlan(BaseModel):
    steps: list[PlanStep] = Field(default_factory=list)


class SqlQueryRecord(BaseModel):
    subquestion_id: str
    sql: str
    tables: list[str] = Field(default_factory=list)
    row_count: int = 0
    rows_preview: list[dict[str, Any]] = Field(default_factory=list)
    duration_ms: int = 0
    error: str | None = None


class GraphQueryRecord(BaseModel):
    subquestion_id: str
    cypher: str
    paths: list[GraphPath] = Field(default_factory=list)
    node_count: int = 0
    duration_ms: int = 0
    error: str | None = None


class Claim(BaseModel):
    claim: str
    supported: bool
    evidence_ids: list[str] = Field(default_factory=list)
    note: str | None = None


class Verification(BaseModel):
    claims: list[Claim] = Field(default_factory=list)
    supported_ratio: float = 0.0


class Answer(BaseModel):
    text: str
    citations: list[Citation] = Field(default_factory=list)
    confidence: float = 0.0
    caveats: list[str] = Field(default_factory=list)


class CitationCheck(BaseModel):
    total: int = 0
    valid: int = 0
    invalid: list[str] = Field(default_factory=list)


class PreviousResearchRef(BaseModel):
    session_id: str
    question: str
    similarity: float


class MemoryUsed(BaseModel):
    user_memory: list[str] = Field(default_factory=list)
    conversation_memory: list[str] = Field(default_factory=list)
    organizational_memory: list[str] = Field(default_factory=list)
    previous_research: list[PreviousResearchRef] = Field(default_factory=list)


class TokenUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0


class ResearchSummary(BaseModel):
    id: str
    question: str
    status: SessionStatus
    complexity: Complexity | None = None
    strategies_used: list[Strategy] = Field(default_factory=list)
    confidence: float | None = None
    created_at: datetime | str
    finished_at: datetime | str | None = None
    duration_ms: int | None = None


class ResearchSession(ResearchSummary):
    user_id: str
    conversation_id: str | None = None
    analysis: QueryAnalysis | None = None
    subquestions: list[SubQuestion] = Field(default_factory=list)
    retrieval_plan: RetrievalPlan | None = None
    sql_queries: list[SqlQueryRecord] = Field(default_factory=list)
    graph_queries: list[GraphQueryRecord] = Field(default_factory=list)
    vector_evidence: list[Evidence] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    corrective_rounds: int = 0
    missing_evidence: list[str] = Field(default_factory=list)
    verification: Verification | None = None
    answer: Answer | None = None
    citation_check: CitationCheck | None = None
    memory_used: MemoryUsed = Field(default_factory=MemoryUsed)
    current_node: str | None = None
    completed_nodes: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    token_usage: TokenUsage = Field(default_factory=TokenUsage)


class ResearchStarted(BaseModel):
    session_id: str
    status: str = "running"


class WorkflowEventOut(BaseModel):
    # TEACHING POINT: this schema is built straight from SQLAlchemy rows
    # (dashboard + /research/{id}/events), so it must opt in to attribute reading.
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str | None = None
    event_type: str
    node: str | None = None
    tool: str | None = None
    message: str
    duration_ms: int | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class DashboardSummary(BaseModel):
    documents_indexed: int
    chunks_indexed: int
    graph_nodes: int
    graph_edges: int
    research_sessions_total: int
    research_sessions_today: int
    open_incidents: int
    avg_research_seconds: float
    recent_sessions: list[ResearchSummary]
    strategy_usage: dict[str, int]
    recent_events: list[WorkflowEventOut]


class GraphDescription(BaseModel):
    nodes: list[dict[str, str]]
    edges: list[dict[str, Any]]


class AgentsResponse(BaseModel):
    agents: list[Any]
    graph: GraphDescription
    recent_runs: list[ResearchSummary]
    stats: dict[str, Any]


Decomposition.model_rebuild()
