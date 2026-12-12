# Phase 6 — Project System Design Evolution

> This document traces how the system design grows across the five sub-tasks of Phase 6.
> Each diagram shows the state of the architecture **at the end of that sub-task**.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview of Phase 6 (RAG Pipeline)

Phase 6 introduces the retrieval infrastructure: the layer that finds evidence from documents,
databases, and a knowledge graph. It is the bridge between the AI brain (Phase 5) and the
orchestrated workflow (Phases 9–11).

| Sub-Task | What It Adds |
|----------|-------------|
| P6-1 | `rag/ingest.py` — `DocumentChunk`, `parse_document()`, `chunk_text()`, `load_documents()` |
| P6-2 | `rag/vector_store.py` — `VectorStoreService` protocol + `InMemoryVectorStore` |
| P6-3 | `rag/graph_store.py` — `GraphStoreService` protocol + `InMemoryGraphStore` + typed traversals |
| P6-4 | `rag/retriever.py` — `BM25Index`, `HybridRetriever`, RRF fusion |
| P6-5 | `rag/sql_retrieval.py` — `validate_sql()`, SQL templates, `SQLRetriever` |

---

## System State Inherited from Phase 5

Before Phase 6, the system has HTTP routes, security, a database, seed data, and the AI schema
layer — but no retrieval. The research endpoint accepts questions and immediately returns 202,
but the background workflow cannot retrieve any evidence.

```mermaid
flowchart TD
    subgraph core ["backend/app/core/"]
        CFG["config.py"]
        SEC["security.py"]
        LLM["llm.py\nget_llm() · get_embedding_model()\nFakeLLM · FakeEmbeddings"]
    end

    subgraph schemas ["backend/app/schemas/"]
        COMMON["common.py\nEvidence · SubQuestion\nResearchState · StrategyEnum"]
    end

    subgraph api ["backend/app/api/"]
        BR["browse.py"]
        RA["research.py\nPOST → 202"]
    end

    subgraph data ["Persistence"]
        DB["SQLite\nresearch_sessions"]
    end

    LLM --> COMMON
    SEC --> BR
    SEC --> RA
    RA --> DB
    BR --> DB

    style schemas fill:#e8f4fd
```

**Gap highlighted by Phase 6:** No `rag/` module exists. The research workflow cannot retrieve
documents, query the graph, or run SQL. `Evidence` objects cannot be created by any retriever.

---

## Design at P6-1 · Document Parsing and Chunking

### What is added

A new module `rag/ingest.py` that reads markdown and text files, splits them into overlapping
chunks, and returns `DocumentChunk` objects — ready for embedding.

```mermaid
flowchart TD
    subgraph ingest ["rag/ingest.py  ← NEW"]
        PARSE["parse_document(path)\nReads .md, .txt files\nReturns raw text"]
        CHUNK["chunk_text(text, ...)\nSliding window: 512 chars\nOverlap: 64 chars\nReturns list[DocumentChunk]"]
        LOAD["load_documents(directory)\nRecursively scans dir\nParses + chunks all files"]
        DC["DocumentChunk\nid · source_file · chunk_index\ncontent · metadata"]
    end

    subgraph docs ["sample_data/documents/"]
        PM1["payments-postmortem-q4-2023.md"]
        PM2["payments-postmortem-q1-2024.md"]
        PM3["payments-postmortem-q2-2024.md"]
        ADR["adr-007-circuit-breakers.md"]
        POL["data-retention-policy.md"]
        VEN["vendor-note-processor-update.md"]
        SUM["q3-2024-reliability-summary.md"]
    end

    PM1 & PM2 & PM3 & ADR & POL & VEN & SUM -->|"file path"| PARSE
    PARSE -->|"raw text"| CHUNK
    CHUNK -->|"list[DocumentChunk]"| DC
    LOAD --> PARSE
```

### Chunking strategy

```mermaid
flowchart LR
    RAW["Full document\n'The Payments API experienced\na severe latency spike...\n\n...root cause: connection pool...\n\n...corrective actions: circuit breakers...'"]
    C1["Chunk 0\n'The Payments API experienced\na severe latency spike during\nBlack Friday pre-sale traffic...'"]
    C2["Chunk 1 (overlaps)\n'...Black Friday pre-sale traffic.\nP95 latency rose from 120ms to\n4,500ms. Root cause: connection\npool exhaustion...'"]
    C3["Chunk 2 (overlaps)\n'...Root cause: connection pool\nexhaustion in the upstream\ndatabase. Corrective actions:\n1. Circuit breaker added...'"]

    RAW -->|"512 chars\n+64 overlap"| C1
    RAW -->|"slide window"| C2
    RAW -->|"slide window"| C3
```

---

## Design at P6-2 · Vector Store Protocol and In-Memory Adapter

### What is added

`rag/vector_store.py` with a **protocol** (the contract) and the **InMemoryVectorStore** adapter
(the offline implementation). The protocol allows production to swap in Qdrant with no agent
code changes.

```mermaid
classDiagram
    class VectorStoreService {
        <<Protocol>>
        +add_documents(chunks) int
        +search(query, top_k, score_threshold) list~Evidence~
        +clear() None
        +stats() dict
    }

    class InMemoryVectorStore {
        -_store: list[_StoredChunk]
        -_embedder: Embeddings
        +add_documents(chunks) int
        +search(query, top_k, score_threshold) list~Evidence~
        +clear() None
        +stats() dict
    }

    class QdrantVectorStore {
        <<stub — production adapter>>
        +add_documents(chunks) int
        +search(query, top_k, score_threshold) list~Evidence~
    }

    VectorStoreService <|.. InMemoryVectorStore
    VectorStoreService <|.. QdrantVectorStore
```

### How semantic search works

```mermaid
flowchart LR
    Q["Query:\n'What caused the payment failure?'"]
    QE["embed_query(query)\n→ [0.12, -0.34, 0.87, ...]"]
    CS["Cosine similarity\nfor each stored chunk"]
    TOP["Top-5 chunks\nby similarity score"]
    EV["list[Evidence]\nsource_type=document"]

    Q --> QE --> CS --> TOP --> EV

    subgraph store ["InMemoryVectorStore._store"]
        SC1["Chunk: 'connection pool exhaustion'\nvector: [0.11, -0.33, 0.85, ...]"]
        SC2["Chunk: 'circuit breaker pattern'\nvector: [0.09, -0.31, 0.84, ...]"]
        SC3["Chunk: 'data retention policy'\nvector: [-0.72, 0.44, -0.21, ...]"]
    end

    CS -->|"score=0.98 ← MATCH"| SC1
    CS -->|"score=0.91"| SC2
    CS -->|"score=0.03"| SC3
```

---

## Design at P6-3 · Graph Store — Typed Traversals

### What is added

`rag/graph_store.py` with:
- A `GraphStoreService` protocol
- An `InMemoryGraphStore` seeded with 85 nodes and 260 edges
- Four typed traversal methods that each return `(list[Evidence], cypher_str)`

```mermaid
graph TD
    subgraph GraphStore ["InMemoryGraphStore  — 85 nodes, 260 edges"]
        subgraph svc ["Services (8)"]
            SVC_P["Payments API"]
            SVC_I["Identity Service"]
            SVC_D["Data Pipeline"]
        end
        subgraph teams ["Teams (6)"]
            T_P["Payments Team"]
            T_I["Identity Team"]
            T_D["Data Team"]
        end
        subgraph inc ["Incidents (12)"]
            INC1["inc-001 P1 Q4-2023"]
            INC4["inc-004 P1 Q1-2024"]
            INC8["inc-008 P2 Q2-2024"]
        end
        subgraph cust ["Customers (10)"]
            C1["Acme Corp"]
            C3["GlobalRetail Group"]
            C7["QuickTrade"]
        end
        subgraph dec ["Decisions (12)"]
            ADR7["ADR-007 circuit breakers"]
            PM1["PM-001 Q4 postmortem"]
        end
    end

    SVC_P -->|"OWNED_BY"| T_P
    INC1 -->|"AFFECTS"| SVC_P
    INC4 -->|"AFFECTS"| SVC_P
    INC8 -->|"AFFECTS"| SVC_P
    INC1 -->|"IMPACTED"| C1
    INC1 -->|"IMPACTED"| C3
    INC1 -->|"IMPACTED"| C7
    SVC_P -->|"HAS_DECISION"| ADR7
    SVC_P -->|"HAS_DECISION"| PM1
```

### Typed traversals — the safety model

```mermaid
flowchart TD
    AGENT["Agent node\n(e.g. route_retrieval decides: strategy=graph)"]
    CALL["graph_store.get_service_customers('Payments API')"]
    TRAV["InMemoryGraphStore\n._incoming(svc_id, 'AFFECTS')\n._outgoing(inc_id, 'IMPACTED')"]
    EV["list[Evidence] + cypher_str\nEvery item: source_type=graph\nLocator: (Service:svc-payments)<-[:AFFECTS]-(inc-001)-[:IMPACTED]->(cust-001)"]

    AGENT --> CALL --> TRAV --> EV

    BLOCKED["❌ Free-form Cypher\n(AI-generated query)"]
    style BLOCKED fill:#fcc,stroke:#f00
    BLOCKED -.->|"NEVER EXECUTED"| TRAV
```

---

## Design at P6-4 · Hybrid Retriever

### What is added

`rag/retriever.py` with:
- A pure-Python `BM25Index` for keyword search
- A `HybridRetriever` that combines semantic + BM25 via Reciprocal Rank Fusion (RRF)
- A `retrieve()` dispatcher that routes to the right retriever by strategy

```mermaid
flowchart TD
    QUERY["Sub-question:\n'What decisions were made\nto prevent recurrence?'"]

    subgraph semantic ["Semantic path"]
        EMBED["embed_query(text)\n→ query vector"]
        VSSEARCH["InMemoryVectorStore.search()\n→ semantic_ranked [ev-001, ev-004, ev-002, ...]"]
    end

    subgraph bm25 ["BM25 path"]
        BM25IDX["BM25Index(candidate_texts)\n→ keyword scores"]
        BM25RANK["BM25 ranked list\n[ev-004, ev-001, ev-007, ...]"]
    end

    subgraph fusion ["RRF Fusion"]
        RRF["_rrf_fuse([semantic_ranked, bm25_ranked])\n1/(k+rank₁) + 1/(k+rank₂)"]
        FINAL["Final ranked list\n[ev-004 (appeared in both!), ev-001, ev-002, ...]"]
    end

    QUERY --> EMBED --> VSSEARCH
    QUERY --> BM25IDX --> BM25RANK
    VSSEARCH & BM25RANK --> RRF --> FINAL

    OUT["list[Evidence]  top-k\nAll: source_type=document"]
    FINAL --> OUT
```

### Strategy dispatcher

```mermaid
flowchart LR
    STRAT["strategy =\nvector|hybrid|sql|graph"]
    VEC["retrieve() → HybridRetriever.semantic_only()"]
    HYB["retrieve() → HybridRetriever.search()"]
    SQL["→ SQLRetriever (Phase 10 calls directly)"]
    GR["→ GraphStore (Phase 10 calls directly)"]

    STRAT -->|"vector"| VEC
    STRAT -->|"hybrid"| HYB
    STRAT -->|"sql"| SQL
    STRAT -->|"graph"| GR
```

---

## Design at P6-5 · SQL Retrieval

### What is added

`rag/sql_retrieval.py` with:
- `validate_sql()` — a defence-in-depth safety validator
- SQL templates — pre-written, parameterised queries
- `SQLRetriever` — executes templates against an in-memory SQLite database

```mermaid
flowchart TD
    subgraph safe ["Two-layer SQL safety"]
        T1["Layer 1: SQL Templates\nFixed, pre-approved SQL\nParameters are injected\nsafely via :param binding"]
        T2["Layer 2: validate_sql()\nChecks: SELECT only\nNo semicolons\nAllowlisted tables only\nNo DML/DDL keywords"]
    end

    AGENT["Agent selects:\ntemplate='incidents_by_service'\nparam='Payments API'"]
    EXEC["SQLite in-memory\n(seeded with 12 incidents,\n10 customers, junction table)"]
    EV["list[Evidence]\nsource_type=sql\nlocator=the SQL query"]

    AGENT -->|"SQL template + params"| T1
    T1 -->|"validate_sql(sql)"| T2
    T2 -->|"safe → execute"| EXEC
    EXEC --> EV

    BLOCKED["❌ Dangerous SQL\n'DROP TABLE incidents'"]
    style BLOCKED fill:#fcc,stroke:#f00
    BLOCKED -->|"validate_sql()"| FAIL["ValueError: SQL must begin with SELECT"]
    style FAIL fill:#fcc,stroke:#f00
```

### SQL safety validator logic

```mermaid
flowchart TD
    SQL["SQL string input"]
    CHECK1{"Starts with SELECT?"}
    CHECK2{"Contains semicolon?"}
    CHECK3{"Blocked DML/DDL keyword?"}
    CHECK4{"Tables all in allowlist?"}
    PASS["✓ SQL is safe — execute"]
    FAIL1["ValueError: must begin with SELECT"]
    FAIL2["ValueError: no semicolons"]
    FAIL3["ValueError: blocked keyword"]
    FAIL4["ValueError: table not in schema"]

    SQL --> CHECK1
    CHECK1 -->|"No"| FAIL1
    CHECK1 -->|"Yes"| CHECK2
    CHECK2 -->|"Yes"| FAIL2
    CHECK2 -->|"No"| CHECK3
    CHECK3 -->|"Yes"| FAIL3
    CHECK3 -->|"No"| CHECK4
    CHECK4 -->|"No"| FAIL4
    CHECK4 -->|"Yes"| PASS
```

---

## Full Architecture After Phase 6

```mermaid
flowchart TD
    subgraph core ["backend/app/core/"]
        CFG["config.py"]
        SEC["security.py"]
        LLM["llm.py\nget_llm() · get_embedding_model()"]
    end

    subgraph schemas ["backend/app/schemas/"]
        COMMON["common.py\nEvidence · ResearchState"]
    end

    subgraph api ["backend/app/api/"]
        BR["browse.py"]
        RA["research.py"]
    end

    subgraph rag ["rag/  ← NEW PHASE 6"]
        INGEST["ingest.py\nparse_document()\nchunk_text()\nload_documents()"]
        VS["vector_store.py\nVectorStoreService protocol\nInMemoryVectorStore\nget_vector_store()"]
        GS["graph_store.py\nGraphStoreService protocol\nInMemoryGraphStore (85 nodes)\nTyped traversals"]
        RET["retriever.py\nBM25Index\nHybridRetriever\nRRF fusion\nretrieve()"]
        SQL["sql_retrieval.py\nvalidate_sql()\nSQL templates\nSQLRetriever (SQLite)"]
    end

    subgraph docs ["sample_data/documents/ (7 files)"]
        DOCFILES["postmortems · ADRs\npolicies · runbooks"]
    end

    subgraph data ["Persistence"]
        DB["SQLite\nresearch_sessions"]
        MEMVS["In-memory vector index"]
        MEMGRAPH["In-memory graph\n85 nodes · 260 edges"]
        MEMDB["In-memory SQLite\n12 incidents · 10 customers"]
    end

    CFG --> LLM
    CFG --> VS
    CFG --> GS
    LLM -->|"get_embedding_model()"| INGEST
    LLM -->|"embed_query()"| VS
    INGEST --> VS
    DOCFILES --> INGEST
    VS --> RET
    GS --> data
    VS --> MEMVS
    SQL --> MEMDB
    COMMON --> rag
    SEC --> BR
    SEC --> RA
    RA --> DB
    BR --> DB
```

### What Phase 6 unblocks

| Phase | Depends on Phase 6 for |
|-------|------------------------|
| Phase 7 — Guardrails | `validate_sql()` is the SQL safety enforcer; graph typed traversals are the Cypher safety enforcer |
| Phase 9 — Rules | The routing rules assign strategies; retrievers (from Phase 6) execute them |
| Phase 10 — Workflow nodes | The retrieval node calls `retrieve()`, `graph_store`, and `sql_retrieval` |
| Phase 11 — Orchestration | The full 13-node graph needs all retrievers to produce Evidence objects |
| `make demo` | The canonical question requires all three retrieval paths to produce 9 evidence items |
