"""Document Agent + Vector Retrieval Agent.

Document Agent decides *what to search for* (query rewriting / multi-query);
Vector Retrieval Agent runs the hybrid search against Qdrant (or memory).
"""

from __future__ import annotations

import time
from typing import Any

from rag.retriever import multi_query_retrieve, retrieve, rewrite_queries


class DocumentAgent:
    name = "document_agent"
    role = "Document specialist"
    description = "Rewrites sub-questions into document search queries (multi-query) and picks document types to prefer."
    tools = ["rewrite_queries"]

    def queries_for(self, subquestion: dict[str, Any], analysis: dict[str, Any]) -> list[str]:
        entities = [e["name"] for e in analysis.get("entities") or []]
        return rewrite_queries(subquestion["text"], entities)

    def preferred_doc_type(self, subquestion: dict[str, Any]) -> str | None:
        text = subquestion["text"].lower()
        if "decision" in text or "adr" in text:
            return "architecture_decision"
        if "policy" in text:
            return "policy"
        if "incident" in text or "postmortem" in text or "impact" in text:
            return "report"
        return None


class VectorRetrievalAgent:
    name = "vector_retrieval_agent"
    role = "Vector search"
    description = "Hybrid retrieval (semantic + BM25 + RRF + rerank) over document chunks in Qdrant."
    tools = ["search_documents"]

    async def run(
        self, subquestion: dict[str, Any], queries: list[str], doc_type: str | None, top_k: int = 5
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        started = time.perf_counter()
        if len(queries) > 1:
            evidence, info = await multi_query_retrieve(
                queries, top_k=top_k, subquestion_id=subquestion["id"]
            )
        else:
            evidence, info = await retrieve(
                queries[0], top_k=top_k, doc_type=doc_type, subquestion_id=subquestion["id"]
            )
        info["took_ms"] = int((time.perf_counter() - started) * 1000)
        return [e.model_dump() for e in evidence], info
