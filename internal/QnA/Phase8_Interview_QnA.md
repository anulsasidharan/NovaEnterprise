# Phase 8 — Interview Q&A: Memory Service

> All possible interview questions about Phase 8 (Memory), with comprehensive answers.
> Covers both technical and system design angles.

---

## Conceptual / Design Questions

**Q1: Why does an AI research platform need memory?**

A: Without memory, the AI starts completely fresh for every question. It cannot understand follow-up questions ("Who was affected?" — affected by what?), cannot apply a user's preferences from previous sessions, and cannot surface similar past answers to avoid redundant retrieval. Memory transforms the platform from a one-shot query engine into a conversational research assistant that learns and improves with each interaction.

---

**Q2: Why are there FOUR different types of memory instead of one?**

A: Different information has different lifetime, access patterns, and storage needs:
- **Short-term (Redis, TTL):** Recent conversation turns. Volatile by design — no one needs to know what an analyst said 3 months ago in that session.
- **Long-term (SQLite, permanent):** Preferences that must survive restarts. Needs reliable durability.
- **Episodic (Redis, TTL):** A log of workflow decisions during a session. Volatile, like a debugging scratch pad.
- **Semantic (in-process vectors):** Finding similar past answers by meaning. Needs vector similarity; doesn't need persistence between restarts.

Using one generic store would force awkward TTL/no-TTL and vector/non-vector compromises on every stored item.

---

**Q3: Why Redis for short-term memory instead of a database?**

A: Redis is optimised for the exact operations needed:
- `RPUSH` / `LTRIM` for appending to and capping a list
- `EXPIRE` for automatic TTL-based expiry
- Sub-millisecond latency for in-session context retrieval

SQLite could do this, but would require manual cleanup jobs for expired sessions and would be ~100× slower for list operations.

---

**Q4: Why does the semantic memory NOT persist across process restarts?**

A: Intentional design. Semantic memory is a "soft context" layer — it makes the current session more efficient by surfacing similar past answers, but it is not authoritative. Long-term memory (SQLite) is the permanent record. If the in-process vector index were lost, the analyst would just retrieve the full answer from scratch. The tradeoff: simpler infrastructure (no vector database) with acceptable data loss risk (restarts only).

---

**Q5: What is the `@lru_cache` decorator doing on `get_memory_service()`?**

A: It makes `MemoryService` a process-level singleton. The first call constructs the object (opening Redis and SQLite connections). Every subsequent call returns the same object — no reconnection overhead per request. This is similar to how `get_settings()` works in the config module.

---

## Technical Questions

**Q6: How does short-term memory prevent unbounded growth?**

A: Two mechanisms:
1. `LTRIM(key, -MAX_SHORT_TERM_TURNS, -1)` after every `RPUSH` — this trims the Redis list to the last 20 items in a single atomic operation.
2. `EXPIRE(key, 3600)` after every write — the whole key auto-deletes after 1 hour of inactivity.

This means memory per session is bounded at 20 turns × avg ~200 bytes per turn = ~4 KB per active session. Very manageable.

---

**Q7: What happens if Redis is down when the memory service tries to record a turn?**

A: The exception is caught inside `ShortTermMemory.add_turn()` and logged at ERROR level. The calling workflow node receives no exception — it proceeds as if the write succeeded. This is the graceful degradation pattern (CLAUDE.md invariant 7). The analyst gets an answer without memory context rather than an error page.

---

**Q8: Why is the long-term memory SQLite file separate from `data/enterprise.db`?**

A: The app database (`enterprise.db`) is managed by SQLAlchemy with potential Alembic migrations. The memory database (`memory.db`) uses raw `sqlite3` with auto-created tables — no migration framework needed. Keeping them separate means a memory schema change (adding a column) doesn't block an app migration or vice versa. It also means analysts can wipe their memory data without touching the app's operational data.

---

**Q9: How does `SemanticMemory.search()` work technically?**

A: It computes cosine similarity between the query vector and all stored Q&A pair vectors, then returns the top-k by similarity score. The embedding is produced by `get_embedding_model()` — in offline mode this is the `FakeEmbeddings` class which produces deterministic vectors from SHA-256 hashes, so search results are consistent in tests without a real API call.

---

**Q10: How does the test suite isolate the two SQLite databases?**

A: Tests construct `LongTermMemory(tmp_path / "memory.db")` using pytest's `tmp_path` fixture, which provides a unique temporary directory per test. This means no test pollutes another's long-term memory. The app's `enterprise.db` is never touched in unit tests — that belongs to the API test suite.

---

## Architecture Questions

**Q11: Which of the four memory scopes would you scale first if traffic increased 100×?**

A: Short-term and episodic memory — both are Redis-backed. Redis scales horizontally with clustering and can be promoted to a managed service (Redis Cluster, ElastiCache) without code changes. The long-term SQLite would need migration to PostgreSQL. The semantic memory would need migration to a proper vector database (Qdrant, Pinecone). But at 100× traffic, Redis is the first bottleneck since every request writes at least one turn.

---

**Q12: How would you add a fifth memory scope — "working memory" for the current node execution?**

A: Add a `WorkingMemory` class that stores node-local state in a plain Python dict keyed by `(session_id, node_name)`. Add `store_working(session_id, node, data)` and `get_working(session_id, node)` methods to `MemoryService`. Since working memory is purely in-process and scoped to one workflow run, it doesn't need Redis or SQLite — just a dict in the singleton.

---

**Q13: What is the difference between episodic memory and the `workflow_events` table (from Phase 11)?**

A: Episodic memory (Phase 8) is a Redis list — fast, volatile, TTL-based, designed for real-time debugging and session replay within the TTL window. The `workflow_events` table (Phase 11) is SQLAlchemy-managed in `enterprise.db` — durable, queryable by analysts via the browse API, used for dashboards and audit. Episodic memory is a "flight recorder", workflow_events is the "flight log in the database".

---

**Q14: Can two different users' long-term memories be confused?**

A: No. The `long_term_memory` table has a `user_id` column and all queries include `WHERE user_id = ?`. Even if two analysts store preferences with the same category name, the queries are always scoped to the authenticated user's ID. The index `idx_ltm_user_category` ensures this lookup is O(log n).

---

**Q15: What would you change to make the memory service production-ready?**

A: Three changes:
1. **SemanticMemory** → move to a persistent vector store (Qdrant Cloud) so past answers survive restarts
2. **LongTermMemory** → migrate SQLite to PostgreSQL with per-tenant row-level security for multi-tenant isolation
3. **ShortTermMemory** → add Redis cluster for HA; consider Redis Streams instead of Lists for better replay semantics

These are listed in CLAUDE.md §11 as the production path — intentionally not built now to keep the offline demo working.
