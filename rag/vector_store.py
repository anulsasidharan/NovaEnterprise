"""
Vector store protocol and in-memory adapter — Phase 6 (P6-2).

VectorStoreService  Protocol that every adapter must implement.
InMemoryVectorStore Pure-Python in-memory adapter using cosine similarity.
                    No external service required; `make test` and `make demo`
                    work offline with VECTOR_STORE=memory (the default).

The store indexes DocumentChunk objects, embeds them via the configured
embedding model, and returns Evidence objects with source_type="document".
"""
from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from backend.app.core.llm import get_embedding_model
from backend.app.schemas.common import Evidence, SourceTypeEnum
from rag.ingest import DocumentChunk

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------

@runtime_checkable
class VectorStoreService(Protocol):
    """
    Minimal interface shared by all vector store adapters.
    Implementations: InMemoryVectorStore (offline), QdrantVectorStore (production).
    """

    def add_documents(self, chunks: list[DocumentChunk]) -> int:
        """Embed and store chunks.  Returns the number of chunks added."""
        ...

    def search(
        self,
        query: str,
        top_k: int = 5,
        score_threshold: float = 0.0,
    ) -> list[Evidence]:
        """Semantic search.  Returns Evidence objects ordered by descending score."""
        ...

    def clear(self) -> None:
        """Remove all indexed documents."""
        ...

    def stats(self) -> dict:
        """Return health/stats info for the /health/ready endpoint."""
        ...


# ---------------------------------------------------------------------------
# In-memory adapter
# ---------------------------------------------------------------------------

@dataclass
class _StoredChunk:
    chunk: DocumentChunk
    vector: list[float]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two unit-normalised vectors."""
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(x * x for x in b))
    if mag_a == 0.0 or mag_b == 0.0:
        return 0.0
    return dot / (mag_a * mag_b)


class InMemoryVectorStore:
    """
    In-memory vector store backed by a plain Python list.

    Suitable for development and testing (VECTOR_STORE=memory).
    Linear scan O(n) over chunks — fast enough for the sample dataset (~70 chunks).
    Production uses QdrantVectorStore via the same VectorStoreService protocol.
    """

    def __init__(self) -> None:
        self._store: list[_StoredChunk] = []
        self._embedder = get_embedding_model()

    def add_documents(self, chunks: list[DocumentChunk]) -> int:
        if not chunks:
            return 0
        texts = [c.content for c in chunks]
        vectors = self._embedder.embed_documents(texts)
        for chunk, vector in zip(chunks, vectors):
            self._store.append(_StoredChunk(chunk=chunk, vector=vector))
        logger.debug("VectorStore: added %d chunks (total: %d)", len(chunks), len(self._store))
        return len(chunks)

    def search(
        self,
        query: str,
        top_k: int = 5,
        score_threshold: float = 0.0,
    ) -> list[Evidence]:
        if not self._store:
            return []
        query_vec = self._embedder.embed_query(query)

        scored = [
            (_cosine_similarity(query_vec, s.vector), s.chunk)
            for s in self._store
        ]
        scored.sort(key=lambda x: x[0], reverse=True)

        results: list[Evidence] = []
        for score, chunk in scored[:top_k]:
            if score < score_threshold:
                break
            results.append(Evidence(
                id=f"ev-vec-{uuid.uuid4().hex[:8]}",
                source_type=SourceTypeEnum.document,
                locator=chunk.source_file,
                content=chunk.content,
                score=max(0.0, min(1.0, score)),
                metadata={
                    "chunk_id": chunk.id,
                    "chunk_index": chunk.chunk_index,
                    **chunk.metadata,
                },
            ))
        return results

    def clear(self) -> None:
        self._store.clear()

    def stats(self) -> dict:
        return {
            "backend": "memory",
            "chunks": len(self._store),
            "detail": f"memory ({len(self._store)} chunks)",
        }


# ---------------------------------------------------------------------------
# Singleton getter (matches the config-based selection pattern used in llm.py)
# ---------------------------------------------------------------------------

_instance: VectorStoreService | None = None


def get_vector_store() -> VectorStoreService:
    """
    Return the configured vector store.
    Uses Settings.vector_store.  Supported: 'memory' (default), 'qdrant'.
    """
    global _instance
    if _instance is not None:
        return _instance

    from backend.app.core.config import get_settings
    backend = get_settings().vector_store.lower()

    if backend == "memory":
        _instance = InMemoryVectorStore()
        return _instance

    if backend == "qdrant":
        try:
            from qdrant_client import QdrantClient  # type: ignore[import]
        except ImportError:
            raise ImportError(
                "Install qdrant-client: pip install qdrant-client"
            ) from None
        # Thin wrapper — full implementation in production adapters
        raise NotImplementedError(
            "QdrantVectorStore adapter is defined in the production adapter layer. "
            "Set VECTOR_STORE=memory for local development."
        )

    raise ValueError(
        f"Unknown vector store backend: '{backend}'. Supported: memory, qdrant"
    )


def reset_vector_store() -> None:
    """Reset the singleton — useful in tests."""
    global _instance
    _instance = None
