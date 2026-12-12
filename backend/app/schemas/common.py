"""
Shared Pydantic models — Phase 5 (P5-3).

Evidence
    The single evidence shape returned by every retriever.
    source_type distinguishes document / sql / graph results.
    locator is retriever-specific: a file path, a SQL query, or a graph node ID.

SubQuestion
    One decomposed part of the analyst's question, with its assigned retrieval strategy.

ResearchState
    The LangGraph workflow state: a TypedDict that every node reads and updates.
    TypedDict is used (not BaseModel) so LangGraph can serialise/deserialise it
    with its built-in JSON checkpointer.

StrategyEnum
    The four retrieval strategies the router can assign.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional
from typing_extensions import TypedDict

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Retrieval strategy
# ---------------------------------------------------------------------------

class StrategyEnum(str, Enum):
    vector = "vector"
    sql = "sql"
    graph = "graph"
    hybrid = "hybrid"


# ---------------------------------------------------------------------------
# Evidence — single shape for all retrievers
# ---------------------------------------------------------------------------

class SourceTypeEnum(str, Enum):
    document = "document"
    sql = "sql"
    graph = "graph"


class Evidence(BaseModel):
    """
    One piece of retrieved evidence.  All retrievers return this model so the
    citation list can cover documents, SQL rows, and graph traversals uniformly.
    """
    id: str = Field(..., description="Unique citation key, e.g. 'ev-001'")
    source_type: SourceTypeEnum = Field(..., description="document | sql | graph")
    locator: str = Field(
        ...,
        description=(
            "Source pointer: file path for documents, SQL query for sql, "
            "node ID or traversal path for graph"
        ),
    )
    content: str = Field(..., description="The retrieved text or serialised row/node")
    score: float = Field(default=1.0, ge=0.0, le=1.0, description="Relevance score [0, 1]")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Provider-specific extras")

    model_config = ConfigDict(use_enum_values=True)


# ---------------------------------------------------------------------------
# Sub-question
# ---------------------------------------------------------------------------

class SubQuestion(BaseModel):
    """One decomposed part of the analyst's question."""
    id: str = Field(..., description="Short unique key, e.g. 'sq1'")
    text: str = Field(..., description="The sub-question text")
    strategy: StrategyEnum = Field(..., description="Retrieval strategy for this sub-question")
    evidence: list[Evidence] = Field(default_factory=list)
    answered: bool = Field(default=False)

    model_config = ConfigDict(use_enum_values=True)


# ---------------------------------------------------------------------------
# ResearchState — LangGraph TypedDict
# ---------------------------------------------------------------------------

class ResearchState(TypedDict, total=False):
    """
    State that flows through every node of the 13-node research workflow.

    Fields are populated progressively:
      analyze_query       → intent, entities, time_range, needs_relationships, needs_aggregation
      assess_complexity   → complexity
      decompose           → sub_questions
      route_retrieval     → (updates strategy on each sub_question)
      retrieval           → (populates evidence on each sub_question)
      collect_evidence    → evidence (merged, deduped, with ids)
      check_missing_evidence → (may add more sub_questions)
      corrective_retrieval → (re-runs retrieval for unanswered sub_questions)
      verify_evidence     → verification_ratio
      synthesize_answer   → answer
      verify_citations    → citation_valid, invalid_citations
    """
    # Inputs
    session_id: str
    question: str

    # analyze_query outputs
    intent: str
    entities: list[str]
    time_range: Optional[str]
    needs_relationships: bool
    needs_aggregation: bool

    # assess_complexity output
    complexity: str                     # simple | moderate | complex

    # decompose output
    sub_questions: list[dict[str, Any]]

    # retrieval outputs (collected after all sub-questions run)
    evidence: list[dict[str, Any]]      # serialised Evidence dicts
    strategies_used: list[str]

    # corrective loop counter
    corrective_rounds: int

    # verify_evidence output
    verification_ratio: float           # fraction of claims with supporting evidence

    # synthesize_answer output
    answer: str

    # verify_citations output
    citation_valid: bool
    invalid_citations: list[str]

    # error accumulator — does not stop the workflow; caught by graceful degradation
    errors: list[str]
