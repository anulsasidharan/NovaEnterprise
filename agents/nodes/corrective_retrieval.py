"""Node 8: corrective retrieval - try alternative strategies for sub-questions that had no evidence.

TEACHING POINT (Corrective RAG): retrieval is not one shot. When the first
pass misses, re-query with rewritten phrasings, a keyword search for exact
identifiers, and the graph as a fallback. Bounded by MAX_CORRECTIVE_ROUNDS.
"""

from __future__ import annotations

from typing import Any

from agents.nodes.common import record_query, tracer_for
from agents.rules import strategy_for
from agents.specialists import GraphAgent
from rag.retriever import multi_query_retrieve, retrieve, rewrite_queries

NODE = "corrective_retrieval"


async def corrective_retrieval(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    analysis = state.get("analysis") or {}
    entities = [e["name"] for e in analysis.get("entities") or []]
    missing_texts = set(state.get("missing_evidence") or [])
    vector_evidence = list(state.get("vector_evidence") or [])
    graph_evidence = list(state.get("graph_evidence") or [])
    graph_queries = list(state.get("graph_queries") or [])
    strategies = set(state.get("strategies_used") or [])
    async with tracer.node(NODE):
        for sq in [s for s in state.get("subquestions") or [] if s["text"] in missing_texts]:
            queries = rewrite_queries(sq["text"], entities)
            hits, info = await multi_query_retrieve(queries, top_k=4, subquestion_id=sq["id"])
            if not hits:
                hits_kw, info = await retrieve(
                    sq["text"], top_k=4, mode="keyword", use_cache=False, subquestion_id=sq["id"]
                )
                hits = [h.model_dump() for h in hits_kw]
            strategies.add("vector")
            vector_evidence.extend(hits)
            await tracer.tool_call(
                "search_documents",
                {"queries": queries, "subquestion": sq["id"], "corrective": True},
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
            if not hits and entities and strategy_for(sq["text"], analysis) in ("graph", "hybrid"):
                try:
                    traversal, result, ms = await GraphAgent().run(sq, analysis, state.get("time_range"))
                    graph_queries.append(
                        {
                            "subquestion_id": sq["id"],
                            "cypher": result.cypher,
                            "paths": [p.to_dict() for p in result.paths[:20]],
                            "node_count": result.node_count,
                            "duration_ms": ms,
                            "error": None,
                        }
                    )
                    graph_evidence.extend(GraphAgent.to_evidence(sq["id"], traversal, result))
                    strategies.add("graph")
                except Exception as exc:  # noqa: BLE001
                    await tracer.record("error", f"graph fallback failed: {exc}"[:300], node=NODE)
    return {
        "vector_evidence": vector_evidence,
        "graph_evidence": graph_evidence,
        "graph_queries": graph_queries,
        "strategies_used": sorted(strategies),
        "corrective_rounds": int(state.get("corrective_rounds") or 0) + 1,
        "completed_nodes": [NODE],
        "current_node": NODE,
    }
