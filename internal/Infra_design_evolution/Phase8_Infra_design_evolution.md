# Phase 8 — Infrastructure Design Evolution

> This document explains the infrastructure wiring, component routing, and
> storage topology changes introduced in Phase 8 (Memory).
> Each Mermaid diagram shows the infrastructure state at the end of a sub-task.

---

## Infrastructure Baseline (Phases 1–7)

Before Phase 8, the infrastructure has three storage backends and one cache.

```mermaid
graph TD
    subgraph Host["Single Host / Docker Compose"]
        subgraph App["Backend App Process"]
            FAST["FastAPI :8001"]
            GUARD2["Guardrails"]
            RAG3["RAG Pipeline"]
        end

        subgraph Storage["Storage"]
            REDIS3[("Redis :6379\n(rate limiting, session tokens)")]
            SQLITE3[("SQLite\ndata/enterprise.db\n(app data)")]
            VSTORE3[("In-memory Vector Store\n(70 chunks)")]
            GRAPHSTORE3[("In-memory Graph Store\n(85 nodes, 260 edges)")]
        end
    end

    FAST --> REDIS3
    FAST --> SQLITE3
    RAG3 --> VSTORE3 & GRAPHSTORE3
```

**Current Redis usage (before Phase 8):**
- Rate limiting: `rate_limit:{ip}` token bucket keys
- Session tokens: JWT (stateless, Redis not actually used for sessions)

---

## P8-1: Redis Gets a Second Responsibility

P8-1 adds conversation memory to Redis alongside the rate limiter.
Both share the same Redis instance; they are isolated by key prefix.

```mermaid
graph TD
    subgraph Host["Host"]
        subgraph App["Backend App Process"]
            FAST2["FastAPI :8001"]
            RATE["Rate Limiter\n(Phase 3)"]
            MEM_ST["ShortTermMemory\n(Phase 8 NEW)"]
        end

        subgraph Redis["Redis :6379"]
            RKEYS1["rate_limit:{ip}\n→ token bucket counters"]
            RKEYS2["memory:short:{session_id}\n→ list of turn dicts  ← NEW P8-1"]
        end
    end

    RATE --> RKEYS1
    MEM_ST --> RKEYS2

    note["Both use the same Redis instance.\nKey namespaces keep them isolated."]
    style note fill:#fff9c4
```

**Key naming convention:**
| Namespace | Pattern | Contents |
|-----------|---------|---------|
| `rate_limit:` | `rate_limit:{client_ip}` | Token bucket integer |
| `memory:short:` | `memory:short:{session_id}` | JSON list of turns |
| `memory:episodic:` | `memory:episodic:{session_id}` | JSON list of events (added P8-3) |

**TTL policy:**
- Rate limit keys: set by rate limiter logic (60 s window)
- Short-term memory: 3600 s (1 hour inactivity)
- Episodic memory: 3600 s (same as short-term)

---

## P8-2: A Second SQLite Database Added

P8-2 adds a separate SQLite file for long-term memory.  The two SQLite databases
are intentionally separate to avoid coupling app data migrations with memory data.

```mermaid
graph TD
    subgraph Host2["Host"]
        subgraph App2["Backend App Process"]
            FAST3["FastAPI :8001"]
            LTM2["LongTermMemory\n(Phase 8 NEW)"]
            ORM["SQLAlchemy ORM\n(app models)"]
        end

        subgraph Data["data/ directory"]
            DB1[("enterprise.db\nSQLite — app data\n(research sessions, audit, etc.)")]
            DB2[("memory.db\nSQLite — user memory  ← NEW P8-2\n(long_term_memory table)")]
        end
    end

    ORM --> DB1
    LTM2 --> DB2

    note2["enterprise.db  → managed by SQLAlchemy / Alembic migrations\nmemory.db      → auto-created by LongTermMemory on first write"]
    style note2 fill:#e3f2fd
```

**Why a separate file?**
- App database uses SQLAlchemy models + potential Alembic migrations
- Memory database uses raw `sqlite3` module — simpler, no migration needed
- Isolating them prevents memory schema changes from blocking app schema changes

---

## P8-3: Complete Memory Infrastructure Topology

After P8-3, the memory module has four scopes across three storage backends.

```mermaid
graph TD
    subgraph Host3["Host"]
        subgraph AppProcess["Backend App Process"]
            FAST4["FastAPI :8001"]

            subgraph MemSvc["memory/memory_service.py\n(singleton via @lru_cache)"]
                STM3["ShortTermMemory"]
                LTM3["LongTermMemory"]
                EPI3["EpisodicMemory"]
                SEM3["SemanticMemory\n(in-process)"]
            end
        end

        subgraph StoreTier["Storage Tier"]
            REDIS4[("Redis :6379\n• memory:short:{sid}  → turns list\n• memory:episodic:{sid} → events list\n• rate_limit:{ip}      → token bucket")]
            DB3[("enterprise.db (SQLite)\napp models")]
            DB4[("memory.db (SQLite)\nlong_term_memory table")]
            VECMEM["In-process vector index\n(Python list of float arrays)"]
        end
    end

    FAST4 --> MemSvc
    STM3 --> REDIS4
    EPI3 --> REDIS4
    LTM3 --> DB4
    SEM3 --> VECMEM

    APP_ORM["SQLAlchemy ORM"] --> DB3

    style MemSvc fill:#e3f2fd
    style StoreTier fill:#f5f5f5
```

---

## Network and Connection Routing

```mermaid
sequenceDiagram
    participant CLI as Client
    participant API as FastAPI :8001
    participant MEM as MemoryService
    participant REDIS as Redis :6379
    participant MEMDB as memory.db (SQLite)
    participant PROC as In-Process (SemanticMemory)

    CLI->>API: POST /api/v1/research
    API->>MEM: add_turn(session_id, "user", question)
    MEM->>REDIS: RPUSH memory:short:{sid} + EXPIRE 3600
    API->>MEM: record_event(session_id, "research_started", {})
    MEM->>REDIS: RPUSH memory:episodic:{sid}
    Note over API: workflow runs (Phase 10)
    API->>MEM: search_semantic(question)
    MEM->>PROC: cosine similarity over in-process vectors
    PROC-->>MEM: top-k past Q&A pairs
    API->>MEM: store_long_term(user_id, "preference", {...})
    MEM->>MEMDB: INSERT INTO long_term_memory
    API-->>CLI: 202 + session_id
```

---

## Offline / Test Wiring

In test mode and `make demo`, the infrastructure changes:

```mermaid
graph TD
    subgraph Test["Test / Offline Mode"]
        subgraph TestApp["App Process (pytest)"]
            STM_T["ShortTermMemory"]
            LTM_T["LongTermMemory"]
            EPI_T["EpisodicMemory"]
        end

        subgraph TestStores["Test Storage"]
            FAKEREDIS["fakeredis.FakeRedis\n(in-memory, decode_responses=True)"]
            TMPDB["tmp_path/memory.db\n(pytest tmp_path fixture)"]
        end
    end

    STM_T & EPI_T --> FAKEREDIS
    LTM_T --> TMPDB

    note3["No real Redis or file I/O needed.\nAll tests pass with USE_FAKE_REDIS=true (default)."]
    style note3 fill:#c8e6c9
```

---

## Key Infrastructure Decisions

| Decision | Infrastructure Impact |
|----------|----------------------|
| Redis key namespacing | Multiple subsystems share one Redis; no port or DB index conflicts |
| Separate `memory.db` file | No migration coupling; can wipe memory without affecting app data |
| `@lru_cache` on `get_memory_service()` | One Redis connection per process — no reconnect overhead per request |
| In-process SemanticMemory | Avoids adding a third vector store dependency; resets on restart (by design) |
| All memory backends in one `MemoryService` | Future: swap each backend independently without touching callers |
