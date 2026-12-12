"""
Tests for rag/retriever.py — P6-4.

Covers:
- BM25Index scoring
- HybridRetriever returns Evidence objects
- retrieve() dispatcher
- RRF fusion
"""
import pytest

from rag.retriever import (
    BM25Index,
    HybridRetriever,
    _rrf_fuse,
    retrieve,
    reset_retriever,
)
from rag.vector_store import InMemoryVectorStore, reset_vector_store
from rag.ingest import DocumentChunk
from backend.app.schemas.common import StrategyEnum


@pytest.fixture(autouse=True)
def reset_singletons():
    reset_retriever()
    reset_vector_store()
    yield
    reset_retriever()
    reset_vector_store()


def _make_store_with_docs() -> InMemoryVectorStore:
    store = InMemoryVectorStore()
    docs = [
        DocumentChunk("d1-c0", "doc1.md", 0, "The Payments API experienced connection pool exhaustion during Black Friday."),
        DocumentChunk("d2-c0", "doc2.md", 0, "Circuit breakers were added after the Q4 2023 incident on the Payments API."),
        DocumentChunk("d3-c0", "doc3.md", 0, "The Identity Service had an auth failure affecting multiple enterprise customers."),
        DocumentChunk("d4-c0", "doc4.md", 0, "Data retention policy requires audit logs to be kept for 7 years."),
        DocumentChunk("d5-c0", "doc5.md", 0, "The Payments Team owns both the Payments API and the Billing Engine."),
    ]
    store.add_documents(docs)
    return store


class TestBM25Index:
    def test_scores_relevant_doc_higher(self):
        corpus = [
            "Payments API latency spike during Black Friday traffic.",
            "Data retention policy requires seven year archive.",
            "The cat sat on the mat.",
        ]
        index = BM25Index(corpus)
        scores = index.score("Payments API latency")
        ranked_indices = [i for i, _s in scores]
        assert ranked_indices[0] == 0  # first doc is most relevant

    def test_empty_corpus(self):
        index = BM25Index([])
        scores = index.score("any query")
        assert scores == []

    def test_query_not_in_corpus_returns_zeros(self):
        index = BM25Index(["hello world", "foo bar"])
        scores = index.score("zzz xyz nonsense term")
        for _i, s in scores:
            assert s == 0.0


class TestRRFFuse:
    def test_item_in_both_lists_scores_higher(self):
        list1 = ["A", "B", "C"]
        list2 = ["B", "A", "D"]
        fused = _rrf_fuse([list1, list2])
        ids = [item_id for item_id, _score in fused]
        # A and B appear in both lists; they should rank above C and D
        assert ids.index("A") < ids.index("C")
        assert ids.index("B") < ids.index("D")

    def test_empty_lists(self):
        fused = _rrf_fuse([])
        assert fused == []


class TestHybridRetriever:
    def test_returns_evidence(self):
        store = _make_store_with_docs()
        ret = HybridRetriever(vector_store=store)
        results = ret.search("Payments API incident", top_k=3)
        assert len(results) >= 1
        for ev in results:
            assert ev.id
            assert ev.content
            assert 0.0 <= ev.score <= 1.0

    def test_top_k_respected(self):
        store = _make_store_with_docs()
        ret = HybridRetriever(vector_store=store)
        results = ret.search("payments circuit breaker", top_k=2)
        assert len(results) <= 2

    def test_empty_query_returns_empty(self):
        store = _make_store_with_docs()
        ret = HybridRetriever(vector_store=store)
        results = ret.search("", top_k=5)
        assert results == []

    def test_semantic_only(self):
        store = _make_store_with_docs()
        ret = HybridRetriever(vector_store=store)
        results = ret.semantic_only("Payments API", top_k=3)
        assert len(results) >= 1

    def test_empty_store_returns_empty(self):
        store = InMemoryVectorStore()
        ret = HybridRetriever(vector_store=store)
        results = ret.search("anything", top_k=5)
        assert results == []


class TestRetrieveDispatcher:
    def test_vector_strategy(self):
        store = _make_store_with_docs()
        reset_retriever()
        import rag.retriever as _ret_module
        _ret_module._retriever_instance = HybridRetriever(vector_store=store)

        results = retrieve("Payments API", strategy=StrategyEnum.vector, top_k=3)
        assert isinstance(results, list)

    def test_hybrid_strategy(self):
        store = _make_store_with_docs()
        reset_retriever()
        import rag.retriever as _ret_module
        _ret_module._retriever_instance = HybridRetriever(vector_store=store)

        results = retrieve("payments circuit breaker", strategy=StrategyEnum.hybrid, top_k=3)
        assert isinstance(results, list)

    def test_sql_strategy_returns_empty_from_dispatcher(self):
        results = retrieve("incidents", strategy=StrategyEnum.sql, top_k=5)
        assert results == []

    def test_graph_strategy_returns_empty_from_dispatcher(self):
        results = retrieve("teams", strategy=StrategyEnum.graph, top_k=5)
        assert results == []
