"""
Tests for rag/vector_store.py — P6-2.
"""
import pytest

from rag.vector_store import InMemoryVectorStore, reset_vector_store
from rag.ingest import DocumentChunk
from backend.app.schemas.common import SourceTypeEnum


@pytest.fixture(autouse=True)
def fresh_store():
    reset_vector_store()
    yield
    reset_vector_store()


class TestInMemoryVectorStore:
    def test_add_and_search_returns_evidence(self):
        store = InMemoryVectorStore()
        chunk = DocumentChunk(
            id="doc-001-chunk-000",
            source_file="documents/payments-postmortem.md",
            chunk_index=0,
            content="The Payments API experienced a severe latency spike during peak traffic.",
        )
        added = store.add_documents([chunk])
        assert added == 1

        results = store.search("Payments API latency", top_k=5)
        assert len(results) >= 1
        assert results[0].source_type == SourceTypeEnum.document

    def test_empty_store_returns_empty(self):
        store = InMemoryVectorStore()
        results = store.search("anything", top_k=5)
        assert results == []

    def test_top_k_respected(self):
        store = InMemoryVectorStore()
        chunks = [
            DocumentChunk(
                id=f"doc-001-chunk-{i:03d}",
                source_file="test.md",
                chunk_index=i,
                content=f"Sentence about topic number {i}.",
            )
            for i in range(10)
        ]
        store.add_documents(chunks)
        results = store.search("topic", top_k=3)
        assert len(results) <= 3

    def test_evidence_has_required_fields(self):
        store = InMemoryVectorStore()
        chunk = DocumentChunk(
            id="doc-001-chunk-000",
            source_file="documents/test.md",
            chunk_index=0,
            content="Circuit breakers prevent cascading failures.",
        )
        store.add_documents([chunk])
        results = store.search("circuit breaker", top_k=1)
        assert len(results) == 1
        ev = results[0]
        assert ev.id
        assert ev.source_type == SourceTypeEnum.document
        assert ev.locator == "documents/test.md"
        assert ev.content
        assert 0.0 <= ev.score <= 1.0

    def test_clear_empties_store(self):
        store = InMemoryVectorStore()
        chunk = DocumentChunk(
            id="doc-001-chunk-000",
            source_file="test.md",
            chunk_index=0,
            content="Some content to index.",
        )
        store.add_documents([chunk])
        store.clear()
        assert store.search("content") == []

    def test_stats_returns_chunk_count(self):
        store = InMemoryVectorStore()
        assert store.stats()["chunks"] == 0
        chunk = DocumentChunk(
            id="doc-001-chunk-000",
            source_file="test.md",
            chunk_index=0,
            content="Test content.",
        )
        store.add_documents([chunk])
        assert store.stats()["chunks"] == 1
        assert store.stats()["backend"] == "memory"

    def test_multiple_documents_added(self):
        store = InMemoryVectorStore()
        chunks = [
            DocumentChunk(
                id=f"doc-00{i}-chunk-000",
                source_file=f"doc{i}.md",
                chunk_index=0,
                content=f"Document {i} content about reliability and incidents.",
            )
            for i in range(5)
        ]
        added = store.add_documents(chunks)
        assert added == 5
        assert store.stats()["chunks"] == 5
