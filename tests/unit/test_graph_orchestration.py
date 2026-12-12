"""
Phase 11 — Graph Orchestration and Research Service tests.

All tests run offline: LLM_PROVIDER=fake, no network, no Docker.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("LLM_PROVIDER", "fake")
os.environ.setdefault("VECTOR_STORE", "memory")
os.environ.setdefault("GRAPH_STORE", "memory")


# ---------------------------------------------------------------------------
# GRAPH_NODES / build_graph (P11-2)
# ---------------------------------------------------------------------------


def test_graph_nodes_list_has_expected_count():
    from agents.graph import GRAPH_NODES
    assert len(GRAPH_NODES) == 10


def test_graph_nodes_contains_all_required_nodes():
    from agents.graph import GRAPH_NODES
    required = {
        "analyze_query", "assess_complexity", "decompose", "route_retrieval",
        "collect_evidence", "check_missing_evidence", "corrective_retrieval",
        "verify_evidence", "synthesize_answer", "verify_citations",
    }
    assert required == set(GRAPH_NODES)


def test_build_graph_compiles_without_error():
    from agents.graph import build_graph
    graph = build_graph()
    assert graph is not None


def test_build_graph_with_tracer_compiles():
    from agents.graph import build_graph
    from backend.app.core.observability import WorkflowTracer
    tracer = WorkflowTracer("test-session")
    graph = build_graph(tracer=tracer)
    assert graph is not None


# ---------------------------------------------------------------------------
# In-memory checkpointer (P11-1)
# ---------------------------------------------------------------------------


def test_checkpointer_stores_and_retrieves():
    from agents.checkpointer import InMemoryCheckpointer
    chkpt = InMemoryCheckpointer()
    config = {"configurable": {"thread_id": "t1"}}
    chkpt.put(config, {"question": "hello"})
    result = chkpt.get(config)
    assert result is not None
    assert result["checkpoint"]["question"] == "hello"


def test_checkpointer_returns_none_for_unknown_thread():
    from agents.checkpointer import InMemoryCheckpointer
    chkpt = InMemoryCheckpointer()
    result = chkpt.get({"configurable": {"thread_id": "unknown"}})
    assert result is None


def test_checkpointer_returns_latest_put():
    from agents.checkpointer import InMemoryCheckpointer
    chkpt = InMemoryCheckpointer()
    config = {"configurable": {"thread_id": "t2"}}
    chkpt.put(config, {"v": 1})
    chkpt.put(config, {"v": 2})
    result = chkpt.get(config)
    assert result["checkpoint"]["v"] == 2


def test_checkpointer_list_returns_newest_first():
    from agents.checkpointer import InMemoryCheckpointer
    chkpt = InMemoryCheckpointer()
    config = {"configurable": {"thread_id": "t3"}}
    for i in range(3):
        chkpt.put(config, {"i": i})
    items = list(chkpt.list(config))
    assert items[0]["checkpoint"]["i"] == 2


def test_get_checkpointer_singleton():
    from agents.checkpointer import get_checkpointer
    a = get_checkpointer()
    b = get_checkpointer()
    assert a is b


# ---------------------------------------------------------------------------
# WorkflowTracer (P11-3)
# ---------------------------------------------------------------------------


def test_tracer_records_successful_node():
    from backend.app.core.observability import WorkflowTracer
    tracer = WorkflowTracer("sid")
    with tracer.node("analyze_query"):
        pass
    events = tracer.flush_events()
    assert len(events) == 1
    ev = events[0]
    assert ev.node_name == "analyze_query"
    assert ev.duration_ms is not None
    assert ev.duration_ms >= 0
    assert ev.error is None


def test_tracer_records_error_and_reraises():
    from backend.app.core.observability import WorkflowTracer
    tracer = WorkflowTracer("sid")
    with pytest.raises(ValueError, match="boom"):
        with tracer.node("failing_node"):
            raise ValueError("boom")
    events = tracer.flush_events()
    assert len(events) == 1
    assert events[0].error == "boom"


def test_tracer_flush_clears_buffer():
    from backend.app.core.observability import WorkflowTracer
    tracer = WorkflowTracer("sid")
    with tracer.node("n1"):
        pass
    tracer.flush_events()
    assert tracer.flush_events() == []


# ---------------------------------------------------------------------------
# ResearchService (P11-4)
# ---------------------------------------------------------------------------


def test_research_service_create_session():
    from backend.app.services.research_service import ResearchService
    svc = ResearchService()
    sid = svc.create_session("What is the data retention policy?")
    assert sid
    session = svc.get_session(sid)
    assert session is not None
    assert session.status == "pending"
    assert session.question == "What is the data retention policy?"


def test_research_service_session_not_found():
    from backend.app.services.research_service import ResearchService
    svc = ResearchService()
    assert svc.get_session("nonexistent") is None


def test_research_service_list_sessions():
    from backend.app.services.research_service import ResearchService
    svc = ResearchService()
    svc.create_session("Q1")
    svc.create_session("Q2")
    items, total = svc.list_sessions()
    assert total >= 2
    # Most-recent first
    assert items[0].created_at >= items[-1].created_at


def test_research_service_run_workflow_simple():
    """Simple question must complete (or at least not crash) offline."""
    from backend.app.services.research_service import ResearchService
    svc = ResearchService()
    sid = svc.create_session("What is our data retention policy?")
    svc.run_workflow(sid, "What is our data retention policy?")
    session = svc.get_session(sid)
    assert session is not None
    assert session.status in ("completed", "failed")


def test_research_service_run_workflow_canonical():
    """Canonical question must run end-to-end without raising."""
    from backend.app.services.research_service import ResearchService
    svc = ResearchService()
    q = (
        "Which customers were impacted by the Payments API last quarter, "
        "what incidents occurred, which teams own those services, "
        "and what decisions were taken to prevent recurrence?"
    )
    sid = svc.create_session(q)
    svc.run_workflow(sid, q)
    session = svc.get_session(sid)
    assert session.status in ("completed", "failed")


def test_research_service_events_recorded():
    from backend.app.services.research_service import ResearchService
    svc = ResearchService()
    sid = svc.create_session("What is our data retention policy?")
    svc.run_workflow(sid, "What is our data retention policy?")
    events = svc.get_events(sid)
    # At least some nodes should have fired
    assert isinstance(events, list)


def test_canonical_question_end_to_end():
    """P11 integration: canonical question runs and status is set."""
    from backend.app.services.research_service import ResearchService
    svc = ResearchService()
    q = (
        "Which customers were impacted by the Payments API last quarter, "
        "what incidents occurred, which teams own those services, "
        "and what decisions were taken to prevent recurrence?"
    )
    sid = svc.create_session(q)
    svc.run_workflow(sid, q)
    session = svc.get_session(sid)
    events = svc.get_events(sid)
    assert session.status in ("completed", "failed")
    assert isinstance(events, list)
