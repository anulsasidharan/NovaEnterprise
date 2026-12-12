"""
Hybrid retriever — semantic + BM25 + RRF + rerank — Phase 6 (P6-4).

HybridRetriever.search(query, top_k)  → list[Evidence]

Pipeline:
  1. Semantic search      vector_store.search(query) → semantic hits with cosine scores
  2. BM25 keyword search  _bm25_search(query, corpus) → keyword hits with TF-IDF-like scores
  3. RRF fusion           reciprocal_rank_fusion(semantic, bm25) → unified ranked list
  4. Rerank (score-based) sort by fused score and return top_k Evidence objects

BM25 is implemented in pure Python (standard library only).
No external package is required; `make test` and `make demo` run offline.

The module also exports a convenience function:
  retrieve(query, strategy, top_k) → list[Evidence]
which dispatches to the correct retriever based on the StrategyEnum.
"""
from __future__ import annotations

import logging
import math
import re
import uuid
from collections import defaultdict
from typing import Iterable

from backend.app.schemas.common import Evidence, SourceTypeEnum, StrategyEnum
from rag.vector_store import get_vector_store

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# BM25 implementation (pure Python, no external packages)
# ---------------------------------------------------------------------------

_K1 = 1.5  # term frequency saturation parameter
_B = 0.75   # length normalisation parameter


def _tokenize(text: str) -> list[str]:
    """Simple tokeniser: lowercase, split on non-alphanumeric."""
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25Index:
    """
    Minimal BM25 index for a fixed corpus.

    Usage:
        index = BM25Index(["doc text 1", "doc text 2", ...])
        scores = index.score("query text")  # list of (score, doc_index)
    """

    def __init__(self, corpus: list[str]) -> None:
        self._corpus = corpus
        self._n = len(corpus)
        self._tokenised: list[list[str]] = [_tokenize(d) for d in corpus]
        self._doc_lens = [len(t) for t in self._tokenised]
        self._avg_dl = sum(self._doc_lens) / self._n if self._n else 1.0

        # Build inverted index: term → {doc_index: term_freq}
        self._idf: dict[str, float] = {}
        self._tf: list[dict[str, int]] = []

        df: dict[str, int] = defaultdict(int)
        for doc_tokens in self._tokenised:
            term_freq: dict[str, int] = defaultdict(int)
            for t in doc_tokens:
                term_freq[t] += 1
            self._tf.append(dict(term_freq))
            for t in term_freq:
                df[t] += 1

        for term, freq in df.items():
            self._idf[term] = math.log((self._n - freq + 0.5) / (freq + 0.5) + 1)

    def score(self, query: str) -> list[tuple[float, int]]:
        """Return (bm25_score, doc_index) for every document, sorted descending."""
        q_tokens = _tokenize(query)
        scores: list[float] = [0.0] * self._n
        for term in q_tokens:
            if term not in self._idf:
                continue
            idf = self._idf[term]
            for i in range(self._n):
                tf = self._tf[i].get(term, 0)
                dl = self._doc_lens[i]
                numerator = tf * (_K1 + 1)
                denominator = tf + _K1 * (1 - _B + _B * dl / self._avg_dl)
                scores[i] += idf * numerator / denominator if denominator > 0 else 0.0
        return sorted(enumerate(scores), key=lambda x: x[1], reverse=True)


# ---------------------------------------------------------------------------
# Reciprocal Rank Fusion
# ---------------------------------------------------------------------------

_RRF_K = 60  # standard constant from the original RRF paper


def _rrf_fuse(
    ranked_lists: list[list[str]],
    k: int = _RRF_K,
) -> list[tuple[float, str]]:
    """
    Reciprocal Rank Fusion over multiple ranked lists of item IDs.
    Returns [(fused_score, item_id)] sorted descending.
    """
    scores: dict[str, float] = defaultdict(float)
    for ranked in ranked_lists:
        for rank, item_id in enumerate(ranked, start=1):
            scores[item_id] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


# ---------------------------------------------------------------------------
# Hybrid Retriever
# ---------------------------------------------------------------------------

class HybridRetriever:
    """
    Combines semantic (vector) search with BM25 keyword search and merges
    the ranked lists using Reciprocal Rank Fusion (RRF).

    The corpus for BM25 is rebuilt whenever documents are added to the vector
    store.  For the sample dataset (~70 chunks) this is fast enough to do on
    every retrieval call.  A larger corpus would cache the index.
    """

    def __init__(self, vector_store=None) -> None:
        self._vs = vector_store or get_vector_store()

    def _build_bm25_corpus(
        self,
        query: str,
        fetch_k: int = 50,
    ) -> tuple[list[str], list[Evidence], BM25Index]:
        """
        Fetch a large candidate set via semantic search, then build a BM25
        index over that candidate set for keyword re-ranking.
        """
        candidates: list[Evidence] = self._vs.search(query, top_k=fetch_k)
        texts = [e.content for e in candidates]
        index = BM25Index(texts)
        ids = [e.id for e in candidates]
        return ids, candidates, index

    def search(
        self,
        query: str,
        top_k: int = 5,
        semantic_weight: float = 0.6,
        bm25_weight: float = 0.4,
    ) -> list[Evidence]:
        """
        Hybrid search: semantic + BM25 merged via RRF.

        Steps:
          1. Retrieve top-50 candidates from vector store (semantic).
          2. Build BM25 index over those 50 candidates.
          3. Score the same 50 candidates with BM25.
          4. RRF-fuse the two ranked lists.
          5. Return the top_k Evidence objects, scores normalised to [0, 1].
        """
        if not query.strip():
            return []

        # Step 1 + 2: semantic candidates + BM25 index
        try:
            candidate_ids, candidates, bm25 = self._build_bm25_corpus(query, fetch_k=50)
        except Exception as exc:
            logger.warning("Hybrid retrieval failed (%s) — falling back to empty list", exc)
            return []

        if not candidates:
            return []

        id_to_evidence: dict[str, Evidence] = {e.id: e for e in candidates}

        # Step 3: BM25 ranking over the candidate set
        bm25_scores = bm25.score(query)
        bm25_ranked = [candidate_ids[i] for i, _score in bm25_scores]

        # Step 4: RRF fusion of semantic and BM25 rankings
        fused = _rrf_fuse([candidate_ids, bm25_ranked])

        # Step 5: collect top_k and renumber evidence ids
        results: list[Evidence] = []
        max_rrf = fused[0][1] if fused else 1.0
        for ev_id, rrf_score in fused[:top_k]:
            original = id_to_evidence.get(ev_id)
            if original is None:
                continue
            normalised_score = min(1.0, rrf_score / max_rrf) if max_rrf > 0 else 0.0
            results.append(Evidence(
                id=f"ev-hyb-{uuid.uuid4().hex[:8]}",
                source_type=original.source_type,
                locator=original.locator,
                content=original.content,
                score=normalised_score,
                metadata={**original.metadata, "rrf_score": rrf_score},
            ))

        logger.debug("HybridRetriever.search('%s'): %d results", query[:50], len(results))
        return results

    def semantic_only(self, query: str, top_k: int = 5) -> list[Evidence]:
        """Pure semantic search — used for the 'vector' strategy."""
        return self._vs.search(query, top_k=top_k)


# ---------------------------------------------------------------------------
# Convenience dispatcher
# ---------------------------------------------------------------------------

_retriever_instance: HybridRetriever | None = None


def get_retriever() -> HybridRetriever:
    global _retriever_instance
    if _retriever_instance is None:
        _retriever_instance = HybridRetriever()
    return _retriever_instance


def reset_retriever() -> None:
    global _retriever_instance
    _retriever_instance = None


def retrieve(
    query: str,
    strategy: str | StrategyEnum = StrategyEnum.vector,
    top_k: int = 5,
) -> list[Evidence]:
    """
    Dispatch retrieval based on strategy.

    'vector'  → semantic search only (HybridRetriever.semantic_only)
    'hybrid'  → semantic + BM25 + RRF (HybridRetriever.search)
    'sql'     → not handled here (use sql_retrieval.SQLRetriever directly)
    'graph'   → not handled here (use graph_store.InMemoryGraphStore directly)
    """
    strategy_str = str(strategy)
    ret = get_retriever()

    if strategy_str == "vector":
        return ret.semantic_only(query, top_k=top_k)

    if strategy_str == "hybrid":
        return ret.search(query, top_k=top_k)

    logger.debug(
        "retrieve(): strategy '%s' is not handled by the vector retriever — returning empty list",
        strategy_str,
    )
    return []
