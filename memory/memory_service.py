"""
Four-scope memory service — Phase 8.

P8-1  Short-term memory   Redis, TTL-based.  Stores recent conversation turns
                          keyed by session_id.  Expires automatically.

P8-2  Long-term memory    SQLite (via raw sqlite3, not SQLAlchemy, so this
                          module stays independent of the ORM layer).  Persisted
                          across sessions; keyed by user_id + category.

P8-3  Memory service      MemoryService is the unified interface.  It surfaces
                          all four scopes and delegates each to the right backend.

The four scopes:
  short_term   — recent turns (Redis, TTL = SHORT_TERM_TTL_SECONDS)
  long_term    — user preferences and learned patterns (SQLite)
  semantic     — past Q&A pairs stored as vector embeddings (in-memory vector store)
  episodic     — full session replay log (Redis list, same TTL as short_term)

Design choices:
  - Redis is accessed through the same get_redis() factory used elsewhere.
  - Long-term SQLite table is auto-created on first use inside `data/memory.db`.
  - Semantic scope is backed by the application-level VectorStoreService so the
    test suite runs offline without a real embedding API.
  - None of the four scopes can crash the calling workflow: every public method
    catches and logs exceptions, then returns a safe default.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SHORT_TERM_TTL_SECONDS = 3600  # 1 hour
LONG_TERM_DB_PATH = Path("data/memory.db")
MAX_SHORT_TERM_TURNS = 20      # keep the last N turns per session
MAX_EPISODIC_EVENTS = 100      # keep the last N episodic events per session


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------

@dataclass
class MemoryEntry:
    """One item stored in any memory scope."""
    id: str
    scope: str                   # short_term | long_term | semantic | episodic
    session_id: str
    user_id: str
    category: str                # e.g. "conversation_turn", "preference", "qa_pair"
    content: dict[str, Any]
    metadata: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Short-term memory  (P8-1)
# ---------------------------------------------------------------------------

class ShortTermMemory:
    """
    Redis-backed conversation memory.

    Each session keeps a JSON-encoded list of turn dicts under the key
    ``memory:short:<session_id>``.  The list is capped at MAX_SHORT_TERM_TURNS
    and expires after SHORT_TERM_TTL_SECONDS of inactivity.
    """

    def __init__(self, redis_client: Any) -> None:
        self._r = redis_client

    def _key(self, session_id: str) -> str:
        return f"memory:short:{session_id}"

    def add_turn(self, session_id: str, role: str, content: str) -> None:
        """Append a conversation turn and trim the list to the most recent N."""
        try:
            key = self._key(session_id)
            turn = json.dumps({"role": role, "content": content})
            self._r.rpush(key, turn)
            self._r.ltrim(key, -MAX_SHORT_TERM_TURNS, -1)
            self._r.expire(key, SHORT_TERM_TTL_SECONDS)
        except Exception:
            logger.exception("ShortTermMemory.add_turn failed for session %s", session_id)

    def get_turns(self, session_id: str) -> list[dict[str, str]]:
        """Return recent turns in chronological order."""
        try:
            key = self._key(session_id)
            raw = self._r.lrange(key, 0, -1)
            return [json.loads(t) for t in raw]
        except Exception:
            logger.exception("ShortTermMemory.get_turns failed for session %s", session_id)
            return []

    def clear(self, session_id: str) -> None:
        try:
            self._r.delete(self._key(session_id))
        except Exception:
            logger.exception("ShortTermMemory.clear failed for session %s", session_id)


# ---------------------------------------------------------------------------
# Long-term memory  (P8-2)
# ---------------------------------------------------------------------------

_LONG_TERM_SCHEMA = """
CREATE TABLE IF NOT EXISTS long_term_memory (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    category    TEXT NOT NULL,
    content     TEXT NOT NULL,
    metadata    TEXT NOT NULL DEFAULT '{}',
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_ltm_user_category ON long_term_memory (user_id, category);
"""


class LongTermMemory:
    """
    SQLite-backed persistent memory.

    Stores user preferences, learned patterns, and project-level facts that
    outlive individual research sessions.  The database file is created lazily
    at ``data/memory.db`` the first time a write occurs.
    """

    def __init__(self, db_path: Path = LONG_TERM_DB_PATH) -> None:
        self._db_path = db_path
        self._initialised = False

    def _conn(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        if not self._initialised:
            conn.executescript(_LONG_TERM_SCHEMA)
            conn.commit()
            self._initialised = True
        return conn

    def store(self, user_id: str, category: str, content: dict[str, Any],
              metadata: dict[str, Any] | None = None) -> str:
        """Upsert a long-term memory entry.  Returns the entry id."""
        entry_id = str(uuid.uuid4())
        meta = json.dumps(metadata or {})
        body = json.dumps(content)
        try:
            with self._conn() as conn:
                conn.execute(
                    """
                    INSERT INTO long_term_memory (id, user_id, category, content, metadata)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (entry_id, user_id, category, body, meta),
                )
        except Exception:
            logger.exception("LongTermMemory.store failed for user %s", user_id)
        return entry_id

    def retrieve(self, user_id: str, category: str,
                 limit: int = 10) -> list[dict[str, Any]]:
        """Return the most recent *limit* entries for user+category."""
        try:
            with self._conn() as conn:
                rows = conn.execute(
                    """
                    SELECT id, category, content, metadata, created_at
                    FROM long_term_memory
                    WHERE user_id = ? AND category = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (user_id, category, limit),
                ).fetchall()
            return [
                {
                    "id": r["id"],
                    "category": r["category"],
                    "content": json.loads(r["content"]),
                    "metadata": json.loads(r["metadata"]),
                    "created_at": r["created_at"],
                }
                for r in rows
            ]
        except Exception:
            logger.exception("LongTermMemory.retrieve failed for user %s", user_id)
            return []

    def delete(self, entry_id: str) -> None:
        try:
            with self._conn() as conn:
                conn.execute("DELETE FROM long_term_memory WHERE id = ?", (entry_id,))
        except Exception:
            logger.exception("LongTermMemory.delete failed for id %s", entry_id)


# ---------------------------------------------------------------------------
# Episodic memory  (Redis list, same TTL as short-term)
# ---------------------------------------------------------------------------

class EpisodicMemory:
    """
    Session-scoped event log stored in Redis.

    Records the sequence of workflow decisions within a research session:
    which nodes fired, what strategies were chosen, what evidence was found.
    Useful for session replay and debugging.
    """

    def __init__(self, redis_client: Any) -> None:
        self._r = redis_client

    def _key(self, session_id: str) -> str:
        return f"memory:episodic:{session_id}"

    def record_event(self, session_id: str, event_type: str,
                     data: dict[str, Any]) -> None:
        try:
            key = self._key(session_id)
            event = json.dumps({"event_type": event_type, "data": data})
            self._r.rpush(key, event)
            self._r.ltrim(key, -MAX_EPISODIC_EVENTS, -1)
            self._r.expire(key, SHORT_TERM_TTL_SECONDS)
        except Exception:
            logger.exception("EpisodicMemory.record_event failed for session %s", session_id)

    def get_events(self, session_id: str) -> list[dict[str, Any]]:
        try:
            raw = self._r.lrange(self._key(session_id), 0, -1)
            return [json.loads(e) for e in raw]
        except Exception:
            logger.exception("EpisodicMemory.get_events failed for session %s", session_id)
            return []

    def clear(self, session_id: str) -> None:
        try:
            self._r.delete(self._key(session_id))
        except Exception:
            logger.exception("EpisodicMemory.clear failed for session %s", session_id)


# ---------------------------------------------------------------------------
# Semantic memory  (in-memory vector index over past Q&A pairs)
# ---------------------------------------------------------------------------

class SemanticMemory:
    """
    Retrieves similar past Q&A pairs by cosine similarity.

    Backed by the same in-memory vector index used by the main RAG pipeline.
    Documents are stored as plain text: "Q: <question>  A: <answer>".
    At search time, the top-k most similar past answers are returned.

    The index is built lazily on first use and cleared per process restart.
    This is intentional: semantic memory is a soft context layer, not a
    permanent record — long-term memory owns that responsibility.
    """

    def __init__(self) -> None:
        # List of (text, metadata) pairs stored in insertion order
        self._store: list[tuple[str, dict[str, Any]]] = []
        self._vectors: list[list[float]] = []

    def add(self, question: str, answer: str, metadata: dict[str, Any] | None = None) -> None:
        try:
            from backend.app.core.llm import get_embedding_model
            text = f"Q: {question}  A: {answer}"
            vec = get_embedding_model().embed_query(text)
            self._store.append((text, metadata or {}))
            self._vectors.append(vec)
        except Exception:
            logger.exception("SemanticMemory.add failed")

    def search(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        """Return the top-k most similar past Q&A pairs."""
        if not self._store:
            return []
        try:
            import math
            from backend.app.core.llm import get_embedding_model
            q_vec = get_embedding_model().embed_query(query)

            def cosine(a: list[float], b: list[float]) -> float:
                dot = sum(x * y for x, y in zip(a, b))
                na = math.sqrt(sum(x * x for x in a)) or 1.0
                nb = math.sqrt(sum(x * x for x in b)) or 1.0
                return dot / (na * nb)

            scored = sorted(
                enumerate(self._store),
                key=lambda idx_pair: cosine(self._vectors[idx_pair[0]], q_vec),
                reverse=True,
            )
            return [
                {"text": text, "score": cosine(self._vectors[i], q_vec), "metadata": meta}
                for i, (text, meta) in scored[:top_k]
            ]
        except Exception:
            logger.exception("SemanticMemory.search failed")
            return []


# ---------------------------------------------------------------------------
# Unified MemoryService  (P8-3)
# ---------------------------------------------------------------------------

class MemoryService:
    """
    Four-scope memory service.

    Callers interact with one object; the routing to Redis / SQLite / in-memory
    is hidden behind this interface.  Every method is safe to call even when
    the backing stores are unavailable — exceptions are caught and logged.

    Usage::

        mem = get_memory_service()

        # Short-term: record a conversation turn
        mem.add_turn(session_id="abc", role="user", content="What happened?")
        turns = mem.get_turns(session_id="abc")

        # Long-term: store a user preference
        mem.store_long_term(user_id="u1", category="preference",
                            content={"preferred_format": "bullet_points"})
        prefs = mem.get_long_term(user_id="u1", category="preference")

        # Episodic: record a workflow decision
        mem.record_event(session_id="abc", event_type="strategy_chosen",
                         data={"strategy": "graph"})

        # Semantic: add and retrieve similar past answers
        mem.add_semantic("What is our data retention policy?", "90 days…")
        similar = mem.search_semantic("retention policy")
    """

    def __init__(self) -> None:
        from backend.app.core.redis import get_redis
        _redis = get_redis()
        self.short_term = ShortTermMemory(_redis)
        self.long_term = LongTermMemory()
        self.episodic = EpisodicMemory(_redis)
        self.semantic = SemanticMemory()

    # --- Short-term ---

    def add_turn(self, session_id: str, role: str, content: str) -> None:
        self.short_term.add_turn(session_id, role, content)

    def get_turns(self, session_id: str) -> list[dict[str, str]]:
        return self.short_term.get_turns(session_id)

    def clear_short_term(self, session_id: str) -> None:
        self.short_term.clear(session_id)

    # --- Long-term ---

    def store_long_term(self, user_id: str, category: str,
                        content: dict[str, Any],
                        metadata: dict[str, Any] | None = None) -> str:
        return self.long_term.store(user_id, category, content, metadata)

    def get_long_term(self, user_id: str, category: str,
                      limit: int = 10) -> list[dict[str, Any]]:
        return self.long_term.retrieve(user_id, category, limit)

    def delete_long_term(self, entry_id: str) -> None:
        self.long_term.delete(entry_id)

    # --- Episodic ---

    def record_event(self, session_id: str, event_type: str,
                     data: dict[str, Any]) -> None:
        self.episodic.record_event(session_id, event_type, data)

    def get_events(self, session_id: str) -> list[dict[str, Any]]:
        return self.episodic.get_events(session_id)

    def clear_episodic(self, session_id: str) -> None:
        self.episodic.clear(session_id)

    # --- Semantic ---

    def add_semantic(self, question: str, answer: str,
                     metadata: dict[str, Any] | None = None) -> None:
        self.semantic.add(question, answer, metadata)

    def search_semantic(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        return self.semantic.search(query, top_k)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def get_memory_service() -> MemoryService:
    """Return the process-level MemoryService singleton."""
    return MemoryService()
