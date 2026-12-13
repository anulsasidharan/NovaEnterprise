"""Node 5c: graph retrieval (typed Cypher traversals) for relationship sub-questions."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import record_query, subquestions_for, tracer_for
from agents.specialists import GraphAgent
from rag.graph_store import render_cypher

NODE = "graph_retrieval"


async def graph_retrieval(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    agent = GraphAgent()
    analysis = state.get("analysis") or {}
    records: list[dict[str, Any]] = list(state.get("graph_queries") or [])
    evidence: list[dict[str, Any]] = list(state.get("graph_evidence") or [])
    async with tracer.node(NODE):
        for sq in subquestions_for(state, ("graph", "hybrid")):
            try:
                traversal, result, ms = await agent.run(sq, analysis, state.get("time_range"))
                error = None
            except Exception as exc:  # noqa: BLE001 - graph store down: record and continue
                traversal, result, ms, error = "error", None, 0, str(exc)[:300]
            cypher = render_cypher(result.cypher, result.params) if result else ""
            paths = [p.to_dict() for p in result.paths[:20]] if result else []
            records.append(
                {
                    "subquestion_id": sq["id"],
                    "cypher": cypher,
                    "paths": paths,
                    "node_count": result.node_count if result else 0,
                    "duration_ms": ms,
                    "error": error,
                }
            )
            if result:
                evidence.extend(agent.to_evidence(sq["id"], traversal, result))
            await tracer.tool_call(
                "graph_traverse",
                {"subquestion": sq["id"], "traversal": traversal},
                error or f"{len(paths)} paths",
                ms,
                node=NODE,
            )
            await record_query(
                state,
                subquestion_id=sq["id"],
                strategy="graph",
                query_text=cypher,
                result_count=len(paths),
                duration_ms=ms,
                error=error,
            )
    queue = [n for n in state.get("retrieval_queue") or [] if n != NODE]
    return {
        "graph_queries": records,
        "graph_evidence": evidence,
        "retrieval_queue": queue,
        "strategies_used": sorted(set(state.get("strategies_used") or []) | {"graph"}),
        "completed_nodes": [NODE],
        "current_node": NODE,
    }
