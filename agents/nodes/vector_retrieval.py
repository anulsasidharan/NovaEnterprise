"""Node 5a: vector (hybrid) retrieval for document-oriented sub-questions."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import record_query, subquestions_for, tracer_for
from agents.specialists import DocumentAgent, VectorRetrievalAgent
from app.core.config import settings

NODE = "vector_retrieval"


async def vector_retrieval(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    analysis = state.get("analysis") or {}
    doc_agent, vec_agent = DocumentAgent(), VectorRetrievalAgent()
    evidence: list[dict[str, Any]] = list(state.get("vector_evidence") or [])
    async with tracer.node(NODE):
        targets = (
            subquestions_for(state, ("vector", "hybrid", "keyword")) or (state.get("subquestions") or [])[:1]
        )
        for sq in targets:
            queries = doc_agent.queries_for(sq, analysis)
            hits, info = await vec_agent.run(
                sq, queries, doc_agent.preferred_doc_type(sq), top_k=settings.top_k
            )
            evidence.extend(hits)
            await tracer.tool_call(
                "search_documents",
                {"queries": queries, "subquestion": sq["id"]},
                f"{len(hits)} chunks",
                info.get("took_ms", 0),
                node=NODE,
            )
            await record_query(
                state,
                subquestion_id=sq["id"],
                strategy="vector",
                query_text=" | ".join(queries),
                result_count=len(hits),
                duration_ms=info.get("took_ms", 0),
            )
    queue = [n for n in state.get("retrieval_queue") or [] if n != NODE]
    return {
        "vector_evidence": _dedupe(evidence),
        "retrieval_queue": queue,
        "strategies_used": sorted(set(state.get("strategies_used") or []) | {"vector"}),
        "completed_nodes": [NODE],
        "current_node": NODE,
    }


def _dedupe(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out = []
    for e in items:
        if e["id"] in seen:
            continue
        seen.add(e["id"])
        out.append(e)
    return out
