# Phase 8 — Project System Design Evolution

> This document traces how the system design grows across the three sub-tasks of Phase 8.
> Each diagram shows the state of the architecture **at the end of that sub-task**.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview of Phase 8 (Memory)

Phase 8 adds four memory scopes to the platform.  The existing workflow nodes are
unchanged; memory is a new service layer that supplements the workflow by providing
context from past interactions.

| Sub-Task | What It Adds |
|----------|-------------|
| P8-1 | Short-term Redis memory — `ShortTermMemory`, conversation turns with TTL |
| P8-2 | Long-term SQLite memory — `LongTermMemory`, persistent user preferences |
| P8-3 | Four-scope `MemoryService` — unified interface + episodic + semantic scopes |

---

## System State Inherited from Phase 7

Before Phase 8, the system processes each question from scratch with no context from
previous sessions.  Every retrieval call and every answer is stateless.

```mermaid
flowchart TD
    subgraph Client
        REQ[POST /api/v1/research]
    end

    subgraph API["FastAPI (Phases 1-4)"]
        AUTH[JWT Auth]
        ROUTE[Research Router]
    end

    subgraph Safety["Guardrails (Phase 7)"]
        G1[SQL Guard]
        G2[Injection Shield]
        G3[Output Filter]
        G4[Secret Scrubber]
    end

    subgraph RAG["RAG Pipeline (Phase 6)"]
        VRETR[Vector Retriever]
        SQLRETR[SQL Retriever]
        GRETR[Graph Retriever]
    end

    subgraph Stores["Data Stores"]
        VSTORE[(Vector Store)]
        DB[(SQLite)]
        GRAPHDB[(Graph Store)]
        REDIS[(Redis)]
    end

    REQ --> AUTH --> ROUTE
    ROUTE --> G2 --> RAG
    RAG --> G4
    G4 --> G3
    G3 --> RESP[Answer]

    note["Every question starts fresh — no memory of past sessions"]
    style note fill:#fff9c4
```

---

## P8-1: Short-Term Conversation Memory Added

P8-1 adds `ShortTermMemory` backed by Redis.  It stores the last 20 conversation turns
per session with a 1-hour TTL.  The workflow can now access previous turns in the same
session.

```mermaid
flowchart TD
    subgraph Memory["memory/ — NEW P8-1"]
        STM["ShortTermMemory\n(Redis list, TTL=3600s)"]
        STM_KEY["Key: memory:short:{session_id}"]
    end

    subgraph Redis[(Redis)]
        TURNS["turns list\n[{role, content}, ...]"]
    end

    subgraph Workflow["Research Workflow (future Phase 10)"]
        NODE[Any Workflow Node]
    end

    NODE -- "add_turn(session_id, role, content)" --> STM
    STM -- "RPUSH + LTRIM + EXPIRE" --> TURNS
    NODE -- "get_turns(session_id)" --> STM
    STM -- "LRANGE" --> TURNS

    style Memory fill:#e3f2fd
    style STM fill:#bbdefb
```

**Key design choices:**
- Capped at `MAX_SHORT_TERM_TURNS = 20` to bound memory usage
- TTL of 3600 s means sessions expire automatically — no manual cleanup needed
- Uses the same `get_redis()` factory as the rate limiter, so fakeredis works in tests

---

## P8-2: Long-Term Persistent Memory Added

P8-2 adds `LongTermMemory` backed by SQLite.  It persists user preferences and learned
patterns across sessions.  Unlike the short-term store, this never expires automatically.

```mermaid
flowchart TD
    subgraph Memory["memory/ — GROWING P8-2"]
        STM["ShortTermMemory\n(Redis)"]
        LTM["LongTermMemory\n(SQLite: data/memory.db) — NEW"]
        LTM_TABLE["Table: long_term_memory\n(id, user_id, category, content, metadata)"]
    end

    subgraph Workflow["Research Workflow"]
        NODE[Workflow Nodes]
    end

    NODE -- "store_long_term(user_id, category, content)" --> LTM
    LTM --> LTM_TABLE
    NODE -- "get_long_term(user_id, category)" --> LTM
    LTM -- "SELECT ORDER BY created_at DESC" --> LTM_TABLE

    note["Short-term: Redis (volatile, TTL-based)\nLong-term: SQLite (persistent, manual delete)"]
    style Memory fill:#e3f2fd
    style LTM fill:#bbdefb
    style note fill:#fff9c4
```

**Key design choices:**
- SQLite file at `data/memory.db` is separate from the main app database
- Auto-created on first write — no migration step needed
- `retrieve()` returns most-recent-first — newest preference wins

---

## P8-3: Four-Scope Memory Service Complete

P8-3 completes the memory module by adding episodic memory, semantic memory, and the
`MemoryService` unified interface.

```mermaid
flowchart TD
    subgraph MemoryModule["memory/memory_service.py — COMPLETE P8-3"]
        MS["MemoryService\n(singleton via get_memory_service)"]

        subgraph Scopes
            STM2["ShortTermMemory\nadd_turn / get_turns / clear"]
            LTM2["LongTermMemory\nstore / retrieve / delete"]
            EPI["EpisodicMemory\nrecord_event / get_events / clear"]
            SEM["SemanticMemory\nadd / search (cosine similarity)"]
        end

        MS --> STM2
        MS --> LTM2
        MS --> EPI
        MS --> SEM
    end

    subgraph Backends
        REDIS2[(Redis\nShortTerm + Episodic)]
        SQLITE2[(SQLite\nLongTerm)]
        VECS[("In-Memory Vectors\nSemantic")]
    end

    STM2 --> REDIS2
    EPI --> REDIS2
    LTM2 --> SQLITE2
    SEM --> VECS

    subgraph Callers["Any caller (Phase 10 nodes, future phases)"]
        CALLER[Workflow Node or Service]
    end

    CALLER --> MS

    style MemoryModule fill:#e3f2fd
    style MS fill:#1565c0,color:#fff
```

---

## End-of-Phase System Design: Memory in Context

This diagram shows the complete Phase 8 architecture — where the memory service fits in
the full platform built in Phases 1–8.

```mermaid
flowchart TD
    subgraph Client["Client"]
        REQ2[POST /api/v1/research]
    end

    subgraph API2["FastAPI (Phases 1-4)"]
        AUTH2[JWT Auth + RBAC]
        RATE2[Rate Limiter]
    end

    subgraph Memory2["Memory Service — Phase 8"]
        MS2["MemoryService"]
        ST2["ShortTerm (Redis)"]
        LT2["LongTerm (SQLite)"]
        EP2["Episodic (Redis)"]
        SEM2["Semantic (vectors)"]
    end

    subgraph Safety2["Guardrails — Phase 7"]
        GUARD[SQL+Injection+Output+Secrets]
    end

    subgraph RAG2["RAG Pipeline — Phase 6"]
        RETR[Vector+SQL+Graph Retrievers]
    end

    subgraph Stores2["Data Stores"]
        VSTORE2[(Vector Store)]
        DB2[(SQLite: main app)]
        GRAPH2[(Graph Store)]
        REDIS2[(Redis)]
        MEMDB[(SQLite: memory.db)]
    end

    REQ2 --> AUTH2 --> RATE2
    RATE2 --> MS2
    MS2 --> ST2 --> REDIS2
    MS2 --> LT2 --> MEMDB
    MS2 --> EP2 --> REDIS2
    MS2 --> SEM2
    RATE2 --> GUARD --> RETR
    RETR --> VSTORE2
    RETR --> DB2
    RETR --> GRAPH2

    style Memory2 fill:#e3f2fd
    style MS2 fill:#1565c0,color:#fff
```

---

## Key Design Decisions

| Decision | Why |
|----------|-----|
| Four separate scopes rather than one generic store | Different data has different lifetime and access patterns |
| Redis for short-term and episodic | Both are volatile, need TTL, and benefit from list operations |
| SQLite for long-term | Needs persistence and querying; reuses existing stack |
| In-memory for semantic | Avoids a separate vector DB dependency; resets cleanly on restart |
| All exceptions caught inside MemoryService | Memory failures must never crash the research workflow |
| `@lru_cache` singleton | One Redis connection pool per process; avoids reconnect overhead |
