"""Hybrid retrieval over document chunks: semantic + keyword (BM25) + RRF + rerank + multi-query.

TEACHING POINT:
* semantic search finds *meaning* ("outage" ~ "unavailable")
* keyword search finds *exact terms* ("INC-2031", "PgBouncer")
* reciprocal rank fusion merges both rankings without tuning score scales
* multi-query retrieval runs several phrasings of the same question and fuses them
* the reranker re-orders the fused list using stronger signals
Every result is returned as an `Evidence` with a precise citation locator (doc:slug#chunkN).
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from rank_bm25 import BM25Okapi

from app.core.config import settings
from app.core.redis import get_redis
from app.schemas.common import Evidence
from rag.vector_store import VectorDocument, VectorHit, get_vector_store

logger = logging.getLogger(__name__)
_TOKEN = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "the",
    "a",
    "an",
    "of",
    "to",
    "and",
    "in",
    "on",
    "for",
    "by",
    "was",
    "were",
    "what",
    "which",
    "that",
}


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]


class KeywordIndex:
    """BM25 index over the same chunks that live in the vector store."""

    def __init__(self) -> None:
        self.docs: list[VectorDocument] = []
        self._bm25: BM25Okapi | None = None

    def build(self, docs: list[VectorDocument]) -> None:
        self.docs = [d for d in docs if d.metadata.get("kind", "chunk") == "chunk"]
        self._bm25 = BM25Okapi([tokenize(d.text) for d in self.docs]) if self.docs else None

    def search(self, query: str, top_k: int = 5) -> list[VectorHit]:
        if not self._bm25:
            return []
        scores = self._bm25.get_scores(tokenize(query))
        ranked = sorted(range(len(self.docs)), key=lambda i: scores[i], reverse=True)[:top_k]
        max_score = max(scores) or 1.0
        return [
            VectorHit(
                id=self.docs[i].id,
                text=self.docs[i].text,
                score=float(scores[i] / max_score),
                metadata=self.docs[i].metadata,
            )
            for i in ranked
            if scores[i] > 0
        ]


keyword_index = KeywordIndex()


async def refresh_keyword_index() -> int:
    docs = await get_vector_store().all_documents()
    keyword_index.build(docs)
    return len(keyword_index.docs)


def reciprocal_rank_fusion(
    result_lists: list[list[VectorHit]], k: int = 60, weights: list[float] | None = None
) -> list[VectorHit]:
    fused: dict[str, tuple[float, VectorHit]] = {}
    for idx, hits in enumerate(result_lists):
        weight = weights[idx] if weights and idx < len(weights) else 1.0
        for rank, hit in enumerate(hits):
            score, existing = fused.get(hit.id, (0.0, hit))
            fused[hit.id] = (score + weight / (k + rank + 1), existing)
    merged = [VectorHit(id=h.id, text=h.text, score=s, metadata=h.metadata) for s, h in fused.values()]
    merged.sort(key=lambda h: h.score, reverse=True)
    return merged


def heuristic_rerank(query: str, hits: list[VectorHit], doc_type: str | None = None) -> list[VectorHit]:
    """Cheap reranker: boost title/heading overlap, exact identifiers, matching doc_type."""
    q_tokens = set(tokenize(query))
    identifiers = set(re.findall(r"\b(?:inc|adr|prj|tkt)-\d+\b", query.lower()))
    reranked = []
    for h in hits:
        title_tokens = set(tokenize(f"{h.metadata.get('title', '')} {h.metadata.get('heading', '')}"))
        boost = 0.15 * len(q_tokens & title_tokens) / (len(q_tokens) or 1)
        if identifiers and any(i in h.text.lower() for i in identifiers):
            boost += 0.2
        if doc_type and h.metadata.get("doc_type") == doc_type:
            boost += 0.05
        reranked.append(VectorHit(id=h.id, text=h.text, score=h.score + boost, metadata=h.metadata))
    reranked.sort(key=lambda h: h.score, reverse=True)
    return reranked


async def llm_rerank(query: str, hits: list[VectorHit]) -> list[VectorHit]:
    """Optional LLM reranker (only with a real provider).

    PRODUCTION EXTENSION: use a cross-encoder / rerank API (Cohere, Voyage, bge-reranker).
    """
    if (
        not settings.rerank_enabled
        or settings.llm_provider == "fake"
        or not settings.llm_api_key
        or len(hits) < 2
    ):
        return hits
    from pydantic import BaseModel, Field

    from app.core.llm import get_llm

    class Ranking(BaseModel):
        ordered_ids: list[str] = Field(description="Chunk ids ordered from most to least relevant")

    listing = "\n\n".join(f"[{h.id}] {h.text[:500]}" for h in hits)
    prompt = f"Order these chunks by relevance to the question.\nQuestion: {query}\n\n{listing}"
    try:
        ranking = await get_llm().with_structured_output(Ranking).ainvoke(prompt)
        order = {cid: i for i, cid in enumerate(ranking.ordered_ids)}
        return sorted(hits, key=lambda h: order.get(h.id, len(order)))
    except Exception:  # pragma: no cover
        logger.exception("llm rerank failed; keeping heuristic order")
        return hits


def _stem(token: str) -> str:
    return token[:5]


def relevance_filter(query: str, hits: list[VectorHit], min_ratio: float = 0.3) -> list[VectorHit]:
    """Drop chunks that share too little vocabulary with the query.

    TEACHING POINT: vector search ALWAYS returns top-k, even for questions the corpus cannot answer.
    A cheap lexical overlap gate turns "nearest garbage" into "no evidence", which is what lets the
    corrective-retrieval loop and the caveats work honestly.
    """
    q_tokens = {_stem(t) for t in tokenize(query) if len(t) > 3}
    if not q_tokens:
        return hits
    kept = []
    for h in hits:
        c_tokens = {_stem(t) for t in tokenize(h.text)}
        if len(q_tokens & c_tokens) / len(q_tokens) >= min_ratio:
            kept.append(h)
    return kept


def to_evidence(hit: VectorHit, subquestion_id: str | None = None) -> Evidence:
    meta = dict(hit.metadata)
    body = hit.text.split("\n\n", 1)[-1]
    return Evidence(
        id=hit.id,
        source_type="document",
        title=str(meta.get("title", "Document")),
        snippet=body[:500],
        score=round(float(hit.score), 4),
        metadata={
            "locator": meta.get("locator", f"doc:{meta.get('slug')}#chunk{meta.get('index', 0)}"),
            "heading": meta.get("heading"),
            "doc_type": meta.get("doc_type"),
            "slug": meta.get("slug"),
            "subquestion_id": subquestion_id,
        },
        document_id=meta.get("document_id"),
        chunk_id=hit.id,
    )


async def retrieve(
    query: str,
    *,
    top_k: int | None = None,
    mode: str = "hybrid",
    doc_type: str | None = None,
    use_cache: bool = True,
    subquestion_id: str | None = None,
) -> tuple[list[Evidence], dict[str, Any]]:
    """Main entry point. Returns evidence + timing/debug info."""
    started = time.perf_counter()
    top_k = top_k or settings.top_k
    cache_key = f"rag:{mode}:{doc_type}:{top_k}:{query.strip().lower()[:200]}"
    redis = get_redis()
    if use_cache:
        cached = await redis.get(cache_key)
        if cached:
            items = [Evidence.model_validate(e) for e in json.loads(cached)]
            for item in items:
                item.metadata["subquestion_id"] = subquestion_id
            return items, {
                "mode": mode,
                "took_ms": int((time.perf_counter() - started) * 1000),
                "cache": "hit",
            }

    store = get_vector_store()
    if not keyword_index.docs:
        await refresh_keyword_index()

    fetch_k = max(top_k * 3, 10)
    if mode == "semantic":
        hits = await store.search(query, top_k=fetch_k, filters={"kind": "chunk"})
    elif mode == "keyword":
        hits = keyword_index.search(query, top_k=fetch_k)
    else:
        semantic = await store.search(query, top_k=fetch_k, filters={"kind": "chunk"})
        keyword = keyword_index.search(query, top_k=fetch_k)
        alpha = settings.hybrid_alpha
        hits = reciprocal_rank_fusion([semantic, keyword], weights=[alpha, 1 - alpha])

    hits = relevance_filter(query, heuristic_rerank(query, hits, doc_type))[: top_k * 2]
    hits = await llm_rerank(query, hits)
    evidence = [to_evidence(h, subquestion_id) for h in hits[:top_k]]

    if use_cache:
        await redis.set(cache_key, json.dumps([e.model_dump() for e in evidence]), ex=300)
    return evidence, {"mode": mode, "took_ms": int((time.perf_counter() - started) * 1000), "cache": "miss"}


async def multi_query_retrieve(
    queries: list[str], *, top_k: int | None = None, subquestion_id: str | None = None
) -> tuple[list[Evidence], dict[str, Any]]:
    """Run several phrasings and fuse them (multi-query retrieval)."""
    started = time.perf_counter()
    top_k = top_k or settings.top_k
    lists: list[list[VectorHit]] = []
    store = get_vector_store()
    if not keyword_index.docs:
        await refresh_keyword_index()
    for q in queries:
        semantic = await store.search(q, top_k=top_k * 2, filters={"kind": "chunk"})
        keyword = keyword_index.search(q, top_k=top_k * 2)
        lists.append(reciprocal_rank_fusion([semantic, keyword]))
    fused = relevance_filter(queries[0], heuristic_rerank(queries[0], reciprocal_rank_fusion(lists)))
    evidence = [to_evidence(h, subquestion_id) for h in fused[:top_k]]
    return evidence, {
        "mode": "multi_query",
        "queries": queries,
        "took_ms": int((time.perf_counter() - started) * 1000),
    }


def rewrite_queries(question: str, entities: list[str] | None = None) -> list[str]:
    """Deterministic query expansion used for corrective / multi-query retrieval."""
    base = question.strip()
    variants = [base]
    if entities:
        variants.append(" ".join(entities) + " " + " ".join(t for t in tokenize(base) if len(t) > 4)[:200])
    variants.append(re.sub(r"\b(which|what|who|how|were|was|did|does)\b", "", base, flags=re.I).strip())
    seen: set[str] = set()
    out = []
    for v in variants:
        if v and v.lower() not in seen:
            seen.add(v.lower())
            out.append(v)
    return out[:3]
