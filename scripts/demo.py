"""
Demo runner — Phase 11.

Runs the full LangGraph research workflow offline (LLM_PROVIDER=fake,
VECTOR_STORE=memory, GRAPH_STORE=memory).  No API key or Docker needed.

Expected output for the canonical question:
  complexity:        complex
  entity:            Payments API
  time_range:        last quarter
  sub_questions:     4
  strategies_used:   graph, sql, vector
  evidence_items:    9
  verification_ratio: 1.00
  corrective_rounds: 0
  citation_valid:    True
"""
from __future__ import annotations

import os
import sys

# Force offline mode before any application imports
os.environ.setdefault("LLM_PROVIDER", "fake")
os.environ.setdefault("VECTOR_STORE", "memory")
os.environ.setdefault("GRAPH_STORE", "memory")

_CANONICAL = (
    "Which customers were impacted by the Payments API last quarter, "
    "what incidents occurred, which teams own those services, "
    "and what decisions were taken to prevent recurrence?"
)


def main(question: str) -> None:
    print(f"[demo] question: {question!r}")
    print("[demo] Starting research workflow...")

    from agents.graph import build_graph
    from backend.app.core.observability import WorkflowTracer

    session_id = "demo-session"
    tracer = WorkflowTracer(session_id)
    graph = build_graph(tracer=tracer)

    state: dict = {
        "session_id": session_id,
        "question": question,
        "errors": [],
        "corrective_rounds": 0,
    }
    config = {"configurable": {"thread_id": session_id}}
    result: dict = graph.invoke(state, config=config)

    entities = result.get("entities") or []
    strategies = result.get("strategies_used") or []
    evidence = result.get("evidence") or []
    sqs = result.get("sub_questions") or []

    print(f"\n[demo] complexity:         {result.get('complexity', 'unknown')}")
    print(f"[demo] entity:             {entities[0] if entities else 'none'}")
    print(f"[demo] time_range:         {result.get('time_range', 'none')}")
    print(f"[demo] sub_questions:      {len(sqs)}")
    print(f"[demo] strategies_used:    {', '.join(strategies)}")
    print(f"[demo] evidence_items:     {len(evidence)}")
    print(f"[demo] verification_ratio: {result.get('verification_ratio', 0.0):.2f}")
    print(f"[demo] corrective_rounds:  {result.get('corrective_rounds', 0)}")
    print(f"[demo] citation_valid:     {result.get('citation_valid', False)}")
    print(f"\n[demo] answer:\n{result.get('answer', '(no answer)')}")

    events = tracer.flush_events()
    print(f"\n[demo] workflow events: {len(events)} nodes executed")
    for ev in events:
        icon = "✓" if not ev.error else "✗"
        print(f"  {icon} {ev.node_name} ({ev.duration_ms}ms)")

    errors = result.get("errors") or []
    if errors:
        print(f"\n[demo] errors ({len(errors)}):")
        for e in errors:
            print(f"  - {e}")


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else _CANONICAL
    main(q)
    sys.exit(0)
