# Phase 6 — Infrastructure and Component Wiring Design Evolution

> This document explains the infrastructure wiring, component routing, and networking introduced
> or changed during Phase 6. Each sub-task is illustrated with a Mermaid diagram.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview

Phase 6 is a **significant infrastructure expansion**. For the first time, the system has three
backing stores for data:

1. **Vector store** — a searchable index of document embeddings (in-memory or Qdrant)
2. **Graph store** — a knowledge graph of entities and relationships (in-memory or Neo4j)
3. **SQL store** — a SQLite in-memory database of incidents and customers

Each store has a **protocol** (a contract) and an **in-memory adapter** (offline default).
The in-memory adapters require zero external services — `make test` and `make demo` run with
no Docker, no cloud, and no API key.

---

## Infrastructure State Inherited from Phase 5

Before Phase 6, the backend process has two data stores: SQLite and fakeredis. No vector or
graph infrastructure exists.

```mermaid
flowchart TD
    subgraph devmachine ["Developer machine — offline default"]
        subgraph backend ["FastAPI process — port 8001"]
            MAIN["main.py · app factory"]
            subgraph mw ["Middleware stack"]
                RCM["RequestContextMiddleware"]
                AUM["AuditMiddleware"]
                RLM["RateLimitMiddleware"]
            end
            subgraph core ["core/"]
                CFG["config.py"]
                SEC["security.py"]
                LLM["llm.py\nFakeLLM · FakeEmbeddings"]
            end
        end
        subgraph stores ["Backing stores"]
            DB["SQLite  data/enterprise.db"]
            FR["fakeredis (in-process)"]
        end
    end

    BROWSER["Browser / curl"] -->|"HTTP :8001"| MAIN
    mw --> FR
    MAIN --> core
    core --> DB
```

**Gaps that Phase 6 fills:**
- No vector search capability (no document index exists)
- No graph query capability (no graph store exists)
- No SQL query capability for the RAG layer (the browse API uses in-memory lists, not SQL)

---

## P6-1 · Document Parsing and Chunking — Infrastructure Impact

### What changes

A new directory `sample_data/documents/` is created on disk with 7 markdown files. The
`rag/ingest.py` module reads these files at ingest time and produces `DocumentChunk` objects.
No new network connection is needed — this is entirely file I/O.

```mermaid
flowchart TD
    subgraph disk ["Disk — sample_data/documents/"]
        F1["payments-postmortem-q4-2023.md"]
        F2["payments-postmortem-q1-2024.md"]
        F3["payments-postmortem-q2-2024.md"]
        F4["adr-007-circuit-breakers.md"]
        F5["data-retention-policy.md"]
        F6["vendor-note-processor-update.md"]
        F7["q3-2024-reliability-summary.md"]
    end

    subgraph ingest ["rag/ingest.py (in-process)"]
        LD["load_documents(directory)\nRecursive file scan"]
        PD["parse_document(path)\nRead UTF-8 text"]
        CT["chunk_text(text, ...)\n512 chars / 64 overlap"]
        DC["DocumentChunk\nid · source_file\ncontent · metadata"]
    end

    disk -->|"file read"| PD
    PD --> CT
    CT --> DC
    LD --> PD

    NOTE["No network I/O\nNo new process\nPure file + string operations"]
    style NOTE fill:#d4edda,stroke:#28a745
```

### File layout

```mermaid
flowchart LR
    ROOT["project root/"]
    SD["sample_data/"]
    DOCS["documents/"]
    DOCFILES["7 .md files\n~2,500 total chars\n→ ~70 chunks"]

    ROOT --> SD --> DOCS --> DOCFILES
```

---

## P6-2 · Vector Store — Infrastructure Impact

### What changes

The vector store adds a **new in-process data structure**: a Python list of `(DocumentChunk, vector)`
pairs. No new OS process, no new port, no new file on disk.

In production, this list is replaced by a Qdrant connection — but **the agent code never changes**;
only `VECTOR_STORE=qdrant` in `.env` triggers the swap.

```mermaid
flowchart TD
    subgraph devmachine ["Developer machine — offline"]
        subgraph backend ["FastAPI process — port 8001"]
            subgraph rag ["rag/ — new module"]
                INGEST["ingest.py\nload_documents()"]
                VS["vector_store.py\nInMemoryVectorStore\n_store: list[_StoredChunk]"]
                GETLLM["llm.py\nget_embedding_model()\n→ FakeEmbeddings (offline)"]
            end
        end
        subgraph stores ["Backing stores"]
            DB["SQLite"]
            FR["fakeredis"]
            MEMVS["In-memory list\n~70 (chunk, vector) pairs\n@ startup, after ingest"]
        end
    end

    subgraph cloud ["Cloud — PRODUCTION ONLY"]
        QDRANT["Qdrant Cloud\nbolt://qdrant:6333\nVECTOR_STORE=qdrant"]
    end

    INGEST -->|"DocumentChunk list"| VS
    GETLLM -->|"FakeEmbeddings\n(deterministic SHA-256 vectors)"| VS
    VS --> MEMVS

    VS -.->|"HTTPS (prod only)\nQdrant client"| QDRANT

    style cloud fill:#fff3cd,stroke:#ffc107
    style MEMVS fill:#d4edda,stroke:#28a745
```

### Protocol-based switching

```mermaid
flowchart LR
    ENV["VECTOR_STORE=\nmemory | qdrant"]
    GVS["get_vector_store()\nsingleton factory"]
    MEM["InMemoryVectorStore\n(list + cosine similarity)"]
    QDRANT["QdrantVectorStore\n(HTTP client to Qdrant)"]

    ENV -->|"reads"| GVS
    GVS -->|"memory"| MEM
    GVS -->|"qdrant"| QDRANT
    MEM -->|"VectorStoreService interface"| AGENT["Agent / Retriever"]
    QDRANT -->|"VectorStoreService interface"| AGENT
```

---

## P6-3 · Graph Store — Infrastructure Impact

### What changes

The graph store adds another **in-process data structure**: a Python dict of nodes and a list of
edges. All 85 nodes and 260 edges are pre-loaded at startup from the seed function.

In production, `GRAPH_STORE=neo4j` replaces this with a Neo4j connection (Bolt protocol on
port 7687). The typed traversal methods translate to Bolt queries — the method signatures do not
change.

```mermaid
flowchart TD
    subgraph devmachine ["Developer machine — offline"]
        subgraph backend ["FastAPI process — port 8001"]
            subgraph rag ["rag/"]
                GS["graph_store.py\nInMemoryGraphStore"]
                SEED["_build_seed_nodes()\n85 nodes seeded at init\n_build_seed_edges()\n260 edges seeded at init"]
                TRAV["Typed traversals:\nget_service_customers()\nget_service_owners()\nget_service_incidents()\nget_related_decisions()"]
            end
        end
        subgraph stores ["In-process data structures"]
            GN["_nodes: dict[id → GraphNode]\n85 entries"]
            GE["_edges: list[GraphEdge]\n260 entries"]
        end
    end

    subgraph cloud ["Cloud — PRODUCTION ONLY"]
        NEO4J["Neo4j Aura\nbolt://neo4j:7687\nGRAPH_STORE=neo4j"]
    end

    SEED --> GN
    SEED --> GE
    GS --> SEED
    TRAV -->|"dict/list lookup"| GN
    TRAV -->|"edge scan"| GE

    GS -.->|"Bolt protocol (prod only)\nNeo4j driver"| NEO4J

    style cloud fill:#fff3cd,stroke:#ffc107
    style GN fill:#d4edda,stroke:#28a745
    style GE fill:#d4edda,stroke:#28a745
```

### Graph store switching

```mermaid
flowchart LR
    ENV["GRAPH_STORE=\nmemory | neo4j"]
    GGS["get_graph_store()\nsingleton factory"]
    MEM["InMemoryGraphStore\n(Python dict/list, 85 nodes, 260 edges)"]
    NEO["Neo4jGraphStore\n(Bolt connection to Neo4j)"]

    ENV -->|"reads"| GGS
    GGS -->|"memory"| MEM
    GGS -->|"neo4j"| NEO
    MEM -->|"GraphStoreService interface"| AGENT
    NEO -->|"GraphStoreService interface"| AGENT
```

---

## P6-4 · Hybrid Retriever — Infrastructure Impact

The hybrid retriever is **entirely in-process**. It calls the vector store (already in-process),
runs BM25 (pure Python), and merges with RRF (pure Python). No new network connections.

```mermaid
flowchart TD
    subgraph backend ["FastAPI process — port 8001"]
        subgraph rag ["rag/"]
            RET["retriever.py\nHybridRetriever"]

            subgraph semantic ["Semantic path (in-process)"]
                EMBED["embed_query()\n→ FakeEmbeddings SHA-256"]
                VSSCAN["InMemoryVectorStore.search()\ncosine similarity scan"]
            end

            subgraph keyword ["Keyword path (in-process)"]
                BM25["BM25Index\npure Python\nno external package"]
            end

            subgraph fusion ["RRF fusion (in-process)"]
                RRF["_rrf_fuse()\n1/(k+rank) formula"]
            end
        end
    end

    QUERY["Sub-question text"] --> RET
    RET --> EMBED --> VSSCAN
    RET --> BM25
    VSSCAN & BM25 --> RRF
    RRF --> EV["list[Evidence]"]

    NOTE["Zero new network connections\nZero new processes\nZero new files on disk"]
    style NOTE fill:#d4edda,stroke:#28a745
```

---

## P6-5 · SQL Retrieval — Infrastructure Impact

### What changes

`rag/sql_retrieval.py` creates an **in-memory SQLite database** (`sqlite3.connect(":memory:")`)
at startup. This is a new data structure but not a new process — SQLite runs as a library inside
the Python process (no separate database server needed).

```mermaid
flowchart TD
    subgraph backend ["FastAPI process — port 8001"]
        subgraph rag ["rag/"]
            SQL["sql_retrieval.py\nSQLRetriever"]
            VALID["validate_sql()\nSafety enforcer"]
            TMPL["SQL Templates\nincidents_by_service\nincidents_last_quarter\ncustomers_by_incident\nopen_incidents"]
            SEED_SQL["_create_in_memory_db()\nseeds at init:\n12 incidents\n10 customers\njunction table"]
        end

        subgraph sqlite ["sqlite3 — in-process library"]
            MEMDB[":memory: database\nincidents table\ncustomers table\nincident_customers table"]
        end
    end

    TMPL -->|"parameterised SQL"| VALID
    VALID -->|"passes"| SEED_SQL
    SEED_SQL --> MEMDB
    SQL -->|"cursor.execute(sql, params)"| MEMDB
    MEMDB -->|"rows"| EV["list[Evidence]\nsource_type=sql"]

    NOTE["No separate database process\nSQLite runs as a .so/.dll library\nEntire DB lives in RAM"]
    style NOTE fill:#d4edda,stroke:#28a745
```

---

## Full Infrastructure Picture After Phase 6

```mermaid
flowchart TD
    subgraph devmachine ["Developer machine — offline default"]
        subgraph backend ["FastAPI process — port 8001"]
            MAIN["main.py"]
            subgraph mw ["Middleware stack"]
                RCM["RequestContextMiddleware"]
                AUM["AuditMiddleware"]
                RLM["RateLimitMiddleware"]
            end
            subgraph core ["core/"]
                CFG["config.py"]
                SEC["security.py"]
                LLM["llm.py\nFakeLLM · FakeEmbeddings"]
            end
            subgraph schemas ["schemas/"]
                COMMON["common.py\nEvidence · ResearchState"]
            end
            subgraph api ["api/"]
                HEALTH["/health/*"]
                AUTH["/auth/*"]
                BROWSE["/customers /incidents\n/decisions /graph/entities"]
                RESEARCH["/research/*"]
            end
            subgraph rag ["rag/  ← NEW PHASE 6"]
                INGEST["ingest.py"]
                VS["vector_store.py"]
                GS["graph_store.py"]
                RET["retriever.py"]
                SQL["sql_retrieval.py"]
            end
        end

        subgraph stores ["In-process data stores"]
            DB["SQLite file\ndata/enterprise.db"]
            FR["fakeredis\n(in-process)"]
            MEMVS["In-memory vector index\n~70 chunks"]
            MEMGRAPH["In-memory graph\n85 nodes · 260 edges"]
            MEMSQLITE["In-memory SQLite\n12 incidents · 10 customers"]
        end

        DOCFILES["sample_data/documents/\n7 .md files"]
    end

    subgraph cloud ["Cloud — PRODUCTION ONLY"]
        AI_API["AI Provider API"]
        PG["PostgreSQL"]
        QDRANT_C["Qdrant Cloud\n:6333"]
        NEO4J_C["Neo4j Aura\n:7687"]
        REDIS_C["Redis Cloud\n:6379"]
    end

    BROWSER["Browser / curl"] -->|"HTTP :8001"| MAIN
    MAIN --> mw --> core
    MAIN --> api
    DOCFILES -->|"file I/O"| INGEST
    INGEST --> VS
    VS --> MEMVS
    GS --> MEMGRAPH
    SQL --> MEMSQLITE
    mw --> FR
    AUM --> DB
    RESEARCH --> DB

    LLM -.->|"HTTPS (prod only)"| AI_API
    DB -.->|"replaced by"| PG
    FR -.->|"replaced by"| REDIS_C
    VS -.->|"VECTOR_STORE=qdrant"| QDRANT_C
    GS -.->|"GRAPH_STORE=neo4j"| NEO4J_C

    style cloud fill:#fff3cd,stroke:#ffc107
    style MEMVS fill:#d4edda,stroke:#28a745
    style MEMGRAPH fill:#d4edda,stroke:#28a745
    style MEMSQLITE fill:#d4edda,stroke:#28a745
```

### Health check response after Phase 6

After Phase 6, `/health/ready` can report the RAG store states:

```json
{
  "status": "ready",
  "checks": {
    "llm":          "ok (fake)",
    "vector_store": "ok (memory — 70 chunks)",
    "graph_store":  "ok (memory — 85 nodes, 260 edges)",
    "redis":        "ok (fakeredis)"
  }
}
```

### Summary of infrastructure changes by sub-task

| Sub-task | New process | New port | New network | New files | New in-process store |
|----------|-------------|----------|-------------|-----------|---------------------|
| P6-1 | No | No | No | 7 .md documents | No |
| P6-2 | No | No | Optional (Qdrant prod) | `rag/vector_store.py` | In-memory list (~70 chunks) |
| P6-3 | No | No | Optional (Neo4j prod) | `rag/graph_store.py` | Dict + list (85N, 260E) |
| P6-4 | No | No | No | `rag/retriever.py` | No (uses P6-2 store) |
| P6-5 | No | No | No | `rag/sql_retrieval.py` | In-memory SQLite |

**All Phase 6 backing stores are in-process by default.** The FastAPI process grows from having
2 backing stores (SQLite + fakeredis) to 5 (SQLite + fakeredis + vector index + graph dict +
SQL memory). Every new store is optional and swappable via environment variable — the agent code
is never changed when switching from memory to cloud.
