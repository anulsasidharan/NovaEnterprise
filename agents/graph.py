"""The research LangGraph.

    START
     ↓
    analyze_query
     ↓
    assess_complexity
     ↓
    decompose
     ↓
    route_retrieval ──┬── vector_retrieval ──┐
                      ├── sql_retrieval ─────┤ (each retrieval node routes to the next queued one)
                      └── graph_retrieval ───┘
     ↓
    collect_evidence
     ↓
    check_missing_evidence
     ├── missing & rounds left → corrective_retrieval → collect_evidence
     └── otherwise
     ↓
    verify_evidence
     ↓
    synthesize_answer
     ↓
    verify_citations
     ↓
    END

TEACHING POINT: nodes are functions, edges are data flow, conditional edges
are routing functions. The retrieval router demonstrates dynamic routing (the
set of retrieval nodes depends on the plan) and the missing-evidence check
demonstrates a bounded loop (corrective RAG).
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agents.checkpointer import get_checkpointer
from agents.nodes.analyze_query import analyze_query
from agents.nodes.assess_complexity import assess_complexity
from agents.nodes.check_missing_evidence import check_missing_evidence, route_after_missing_check
from agents.nodes.collect_evidence import collect_evidence
from agents.nodes.corrective_retrieval import corrective_retrieval
from agents.nodes.decompose import decompose
from agents.nodes.graph_retrieval import graph_retrieval
from agents.nodes.route_retrieval import next_retrieval_node, route_retrieval
from agents.nodes.sql_retrieval import sql_retrieval
from agents.nodes.synthesize_answer import synthesize_answer
from agents.nodes.vector_retrieval import vector_retrieval
from agents.nodes.verify_citations import verify_citations
from agents.nodes.verify_evidence import verify_evidence
from agents.state import ResearchState

GRAPH_NODES = [
    ("analyze_query", "Analyze Query"),
    ("assess_complexity", "Query Complexity"),
    ("decompose", "Decomposition"),
    ("route_retrieval", "Retrieval Router"),
    ("vector_retrieval", "Vector"),
    ("sql_retrieval", "SQL"),
    ("graph_retrieval", "Graph"),
    ("collect_evidence", "Evidence Collection"),
    ("check_missing_evidence", "Missing Evidence?"),
    ("corrective_retrieval", "Corrective Retrieval"),
    ("verify_evidence", "Evidence Verification"),
    ("synthesize_answer", "Answer Synthesis"),
    ("verify_citations", "Citation Verification"),
]

GRAPH_EDGES = [
    ("analyze_query", "assess_complexity", None),
    ("assess_complexity", "decompose", None),
    ("decompose", "route_retrieval", None),
    ("route_retrieval", "vector_retrieval", "vector / hybrid"),
    ("route_retrieval", "sql_retrieval", "sql"),
    ("route_retrieval", "graph_retrieval", "graph / hybrid"),
    ("vector_retrieval", "sql_retrieval", "next queued"),
    ("sql_retrieval", "graph_retrieval", "next queued"),
    ("vector_retrieval", "collect_evidence", "done"),
    ("sql_retrieval", "collect_evidence", "done"),
    ("graph_retrieval", "collect_evidence", "done"),
    ("collect_evidence", "check_missing_evidence", None),
    ("check_missing_evidence", "corrective_retrieval", "missing evidence"),
    ("corrective_retrieval", "collect_evidence", None),
    ("check_missing_evidence", "verify_evidence", "complete"),
    ("verify_evidence", "synthesize_answer", None),
    ("synthesize_answer", "verify_citations", None),
]

RETRIEVAL_TARGETS = {
    "vector_retrieval": "vector_retrieval",
    "sql_retrieval": "sql_retrieval",
    "graph_retrieval": "graph_retrieval",
    "collect_evidence": "collect_evidence",
}


def build_graph() -> StateGraph:
    graph = StateGraph(ResearchState)
    graph.add_node("analyze_query", analyze_query)
    graph.add_node("assess_complexity", assess_complexity)
    graph.add_node("decompose", decompose)
    graph.add_node("route_retrieval", route_retrieval)
    graph.add_node("vector_retrieval", vector_retrieval)
    graph.add_node("sql_retrieval", sql_retrieval)
    graph.add_node("graph_retrieval", graph_retrieval)
    graph.add_node("collect_evidence", collect_evidence)
    graph.add_node("check_missing_evidence", check_missing_evidence)
    graph.add_node("corrective_retrieval", corrective_retrieval)
    graph.add_node("verify_evidence", verify_evidence)
    graph.add_node("synthesize_answer", synthesize_answer)
    graph.add_node("verify_citations", verify_citations)

    graph.add_edge(START, "analyze_query")
    graph.add_edge("analyze_query", "assess_complexity")
    graph.add_edge("assess_complexity", "decompose")
    graph.add_edge("decompose", "route_retrieval")
    graph.add_conditional_edges("route_retrieval", next_retrieval_node, RETRIEVAL_TARGETS)
    graph.add_conditional_edges("vector_retrieval", next_retrieval_node, RETRIEVAL_TARGETS)
    graph.add_conditional_edges("sql_retrieval", next_retrieval_node, RETRIEVAL_TARGETS)
    graph.add_conditional_edges("graph_retrieval", next_retrieval_node, RETRIEVAL_TARGETS)
    graph.add_edge("collect_evidence", "check_missing_evidence")
    graph.add_conditional_edges(
        "check_missing_evidence",
        route_after_missing_check,
        {"corrective_retrieval": "corrective_retrieval", "verify_evidence": "verify_evidence"},
    )
    graph.add_edge("corrective_retrieval", "collect_evidence")
    graph.add_edge("verify_evidence", "synthesize_answer")
    graph.add_edge("synthesize_answer", "verify_citations")
    graph.add_edge("verify_citations", END)
    return graph


_compiled: CompiledStateGraph | None = None


async def get_graph() -> CompiledStateGraph:
    """Compiled graph singleton (with checkpointer so runs are inspectable and resumable)."""
    global _compiled
    if _compiled is None:
        _compiled = build_graph().compile(checkpointer=await get_checkpointer())
    return _compiled


def reset_graph() -> None:
    global _compiled
    _compiled = None


def graph_description() -> dict:
    return {
        "nodes": [{"id": nid, "label": label} for nid, label in GRAPH_NODES],
        "edges": [{"source": s, "target": t, "label": label} for s, t, label in GRAPH_EDGES],
    }
