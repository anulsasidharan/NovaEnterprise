"""
LangGraph research workflow — Phase 11 (P11-2).

Defines GRAPH_NODES, GRAPH_EDGES, and build_graph().
Wraps every node in the observability tracer when one is supplied.

The graph has one conditional edge:
  check_missing_evidence → corrective_retrieval   (if unanswered sub-questions exist
                                                   AND corrective_rounds < MAX)
  check_missing_evidence → verify_evidence         (otherwise)

GRAPH_NODES is the source of truth for all node names (CLAUDE.md §3).
"""
from __future__ import annotations

import logging
from typing import Any

from langgraph.graph import StateGraph, END

from backend.app.schemas.common import ResearchState
from agents.nodes.analyze_query import analyze_query
from agents.nodes.assess_complexity import assess_complexity
from agents.nodes.decompose import decompose
from agents.nodes.route_retrieval import route_retrieval
from agents.nodes.collect_evidence import collect_evidence
from agents.nodes.check_missing_evidence import check_missing_evidence
from agents.nodes.corrective_retrieval import corrective_retrieval
from agents.nodes.verify_evidence import verify_evidence
from agents.nodes.synthesize_answer import synthesize_answer
from agents.nodes.verify_citations import verify_citations

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Source of truth — node names (CLAUDE.md §3: "GRAPH_NODES is the source of truth")
# ---------------------------------------------------------------------------

GRAPH_NODES: list[str] = [
    "analyze_query",
    "assess_complexity",
    "decompose",
    "route_retrieval",
    "collect_evidence",
    "check_missing_evidence",
    "corrective_retrieval",
    "verify_evidence",
    "synthesize_answer",
    "verify_citations",
]

# Deterministic edges (excludes conditional edges)
GRAPH_EDGES: list[tuple[str, str]] = [
    ("analyze_query", "assess_complexity"),
    ("assess_complexity", "decompose"),
    ("decompose", "route_retrieval"),
    ("route_retrieval", "collect_evidence"),
    ("collect_evidence", "check_missing_evidence"),
    # conditional: check_missing_evidence → corrective_retrieval OR verify_evidence
    ("corrective_retrieval", "verify_evidence"),
    ("verify_evidence", "synthesize_answer"),
    ("synthesize_answer", "verify_citations"),
    # verify_citations → END
]


# ---------------------------------------------------------------------------
# Conditional edge function
# ---------------------------------------------------------------------------

def _route_after_check(state: ResearchState) -> str:
    """
    Conditional edge: decide whether to run corrective retrieval.

    Goes to corrective_retrieval if:
      - There are unanswered sub-questions (_unanswered_ids is non-empty)
      - AND corrective_rounds < MAX_CORRECTIVE_ROUNDS

    Otherwise goes straight to verify_evidence.
    """
    unanswered: list[str] = state.get("_unanswered_ids") or []  # type: ignore[assignment]
    rounds_done: int = state.get("corrective_rounds") or 0  # type: ignore[assignment]

    from backend.app.core.config import get_settings
    max_rounds = get_settings().max_corrective_rounds

    if unanswered and rounds_done < max_rounds:
        logger.debug(
            "_route_after_check: %d unanswered, rounds=%d → corrective_retrieval",
            len(unanswered),
            rounds_done,
        )
        return "corrective_retrieval"

    logger.debug("_route_after_check: all answered or max rounds reached → verify_evidence")
    return "verify_evidence"


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------

def build_graph(tracer: Any = None):
    """
    Build and compile the research workflow graph.

    Args:
        tracer: Optional WorkflowTracer.  When supplied, every node is wrapped
                so its execution time and errors are recorded.

    Returns:
        A compiled LangGraph CompiledGraph ready for graph.invoke().
    """

    def _wrap(name: str, fn):
        """Wrap a node with the tracer context manager if a tracer is set."""
        if tracer is None:
            return fn

        def _traced(state: ResearchState) -> dict[str, Any]:
            with tracer.node(name, state.get("session_id", "unknown")):
                return fn(state)

        return _traced

    graph = StateGraph(ResearchState)

    # Register nodes
    graph.add_node("analyze_query",          _wrap("analyze_query",          analyze_query))
    graph.add_node("assess_complexity",      _wrap("assess_complexity",      assess_complexity))
    graph.add_node("decompose",              _wrap("decompose",              decompose))
    graph.add_node("route_retrieval",        _wrap("route_retrieval",        route_retrieval))
    graph.add_node("collect_evidence",       _wrap("collect_evidence",       collect_evidence))
    graph.add_node("check_missing_evidence", _wrap("check_missing_evidence", check_missing_evidence))
    graph.add_node("corrective_retrieval",   _wrap("corrective_retrieval",   corrective_retrieval))
    graph.add_node("verify_evidence",        _wrap("verify_evidence",        verify_evidence))
    graph.add_node("synthesize_answer",      _wrap("synthesize_answer",      synthesize_answer))
    graph.add_node("verify_citations",       _wrap("verify_citations",       verify_citations))

    # Entry point
    graph.set_entry_point("analyze_query")

    # Deterministic edges
    graph.add_edge("analyze_query",          "assess_complexity")
    graph.add_edge("assess_complexity",      "decompose")
    graph.add_edge("decompose",              "route_retrieval")
    graph.add_edge("route_retrieval",        "collect_evidence")
    graph.add_edge("collect_evidence",       "check_missing_evidence")

    # Conditional edge from check_missing_evidence
    graph.add_conditional_edges(
        "check_missing_evidence",
        _route_after_check,
        {
            "corrective_retrieval": "corrective_retrieval",
            "verify_evidence":      "verify_evidence",
        },
    )

    graph.add_edge("corrective_retrieval",   "verify_evidence")
    graph.add_edge("verify_evidence",        "synthesize_answer")
    graph.add_edge("synthesize_answer",      "verify_citations")
    graph.add_edge("verify_citations",       END)

    return graph.compile()
