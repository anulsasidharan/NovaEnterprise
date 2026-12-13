"""Node 6: merge evidence from all strategies, de-duplicate, mark sub-questions answered."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import mark_done, tracer_for

NODE = "collect_evidence"
SOURCE_ORDER = {"sql": 0, "graph": 1, "document": 2}


async def collect_evidence(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    async with tracer.node(NODE):
        merged: dict[str, dict[str, Any]] = {}
        for bucket in ("sql_evidence", "graph_evidence", "vector_evidence"):
            for ev in state.get(bucket) or []:
                if ev["id"] not in merged:
                    merged[ev["id"]] = ev
        # order: structured facts first (sql, graph), then documents, each by score; keep answer readable
        evidence = sorted(
            merged.values(),
            key=lambda e: (
                (e.get("metadata") or {}).get("subquestion_id") or "zz",
                SOURCE_ORDER.get(e["source_type"], 3),
                -float(e.get("score", 0)),
            ),
        )
        answered = {(e.get("metadata") or {}).get("subquestion_id") for e in evidence}
        subquestions = mark_done(state.get("subquestions") or [], {i for i in answered if i})
        await tracer.record(
            "node_completed",
            f"{len(evidence)} evidence items ({', '.join(sorted({e['source_type'] for e in evidence}))})",
            node=NODE,
            payload={"count": len(evidence)},
        )
    return {
        "evidence": evidence,
        "subquestions": subquestions,
        "completed_nodes": [NODE],
        "current_node": NODE,
    }
