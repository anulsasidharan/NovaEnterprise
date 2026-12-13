"""Typed LangGraph state for the research workflow.

TEACHING POINT: the state is the single source of truth that flows through
every node. Nodes return *partial* updates; LangGraph merges them. Fields with
an `Annotated[..., reducer]` accumulate instead of overwrite.
"""

from __future__ import annotations

import operator
from datetime import UTC, datetime
from typing import Annotated, Any, TypedDict

from app.core.observability import merge_usage


class ResearchState(TypedDict, total=False):
    # identity
    session_id: str
    user_id: str
    conversation_id: str | None
    question: str
    options: dict[str, Any]

    # understanding
    injection_scan: dict[str, Any]
    analysis: dict[str, Any] | None
    time_range: dict[str, str] | None
    complexity: str | None
    complexity_reason: str | None
    subquestions: list[dict[str, Any]]
    retrieval_plan: dict[str, Any] | None
    retrieval_queue: list[str]

    # retrieval results
    sql_queries: list[dict[str, Any]]
    graph_queries: list[dict[str, Any]]
    vector_evidence: list[dict[str, Any]]
    sql_evidence: list[dict[str, Any]]
    graph_evidence: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    strategies_used: list[str]
    corrective_rounds: int
    missing_evidence: list[str]

    # reasoning outputs (inspectable, never hidden chain-of-thought)
    verification: dict[str, Any] | None
    answer: dict[str, Any] | None
    citation_check: dict[str, Any] | None
    memory_used: dict[str, Any]

    # bookkeeping (accumulating)
    errors: Annotated[list[str], operator.add]
    completed_nodes: Annotated[list[str], operator.add]
    token_usage: Annotated[dict[str, Any], merge_usage]
    current_node: str | None
    status: str  # running | completed | failed | needs_clarification
    started_at: str
    finished_at: str | None
    duration_ms: int | None


NODE_ORDER = [
    "analyze_query",
    "assess_complexity",
    "decompose",
    "route_retrieval",
    "vector_retrieval",
    "sql_retrieval",
    "graph_retrieval",
    "collect_evidence",
    "check_missing_evidence",
    "corrective_retrieval",
    "verify_evidence",
    "synthesize_answer",
    "verify_citations",
]


def initial_state(
    session_id: str,
    user_id: str,
    question: str,
    conversation_id: str | None = None,
    options: dict | None = None,
) -> ResearchState:
    return ResearchState(
        session_id=session_id,
        user_id=user_id,
        conversation_id=conversation_id,
        question=question,
        options=options or {},
        injection_scan={},
        analysis=None,
        time_range=None,
        complexity=None,
        complexity_reason=None,
        subquestions=[],
        retrieval_plan=None,
        retrieval_queue=[],
        sql_queries=[],
        graph_queries=[],
        vector_evidence=[],
        sql_evidence=[],
        graph_evidence=[],
        evidence=[],
        strategies_used=[],
        corrective_rounds=0,
        missing_evidence=[],
        verification=None,
        answer=None,
        citation_check=None,
        memory_used={
            "user_memory": [],
            "conversation_memory": [],
            "organizational_memory": [],
            "previous_research": [],
        },
        errors=[],
        completed_nodes=[],
        token_usage={
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "estimated_cost_usd": 0.0,
        },
        current_node=None,
        status="running",
        started_at=datetime.now(UTC).isoformat(),
        finished_at=None,
        duration_ms=None,
    )


def to_session_dict(state: dict[str, Any]) -> dict[str, Any]:
    """Project the graph state onto the API's `ResearchSession` schema (docs/API_CONTRACT.md)."""
    answer = state.get("answer")
    return {
        "id": state.get("session_id"),
        "question": state.get("question"),
        "status": state.get("status", "running"),
        "complexity": state.get("complexity"),
        "strategies_used": list(state.get("strategies_used") or []),
        "confidence": (answer or {}).get("confidence"),
        "created_at": state.get("started_at"),
        "finished_at": state.get("finished_at"),
        "duration_ms": state.get("duration_ms"),
        "user_id": state.get("user_id"),
        "conversation_id": state.get("conversation_id"),
        "analysis": state.get("analysis"),
        "subquestions": state.get("subquestions") or [],
        "retrieval_plan": state.get("retrieval_plan"),
        "sql_queries": state.get("sql_queries") or [],
        "graph_queries": state.get("graph_queries") or [],
        "vector_evidence": state.get("vector_evidence") or [],
        "evidence": state.get("evidence") or [],
        "corrective_rounds": int(state.get("corrective_rounds") or 0),
        "missing_evidence": state.get("missing_evidence") or [],
        "verification": state.get("verification"),
        "answer": answer,
        "citation_check": state.get("citation_check"),
        "memory_used": state.get("memory_used")
        or {
            "user_memory": [],
            "conversation_memory": [],
            "organizational_memory": [],
            "previous_research": [],
        },
        "current_node": state.get("current_node"),
        "completed_nodes": list(state.get("completed_nodes") or []),
        "errors": list(state.get("errors") or []),
        "token_usage": state.get("token_usage")
        or {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "estimated_cost_usd": 0.0},
    }
