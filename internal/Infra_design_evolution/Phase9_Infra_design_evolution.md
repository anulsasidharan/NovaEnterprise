# Phase 9 — Infrastructure Design Evolution

> This document explains the infrastructure wiring, component routing, and
> storage topology changes introduced in Phase 9 (Deterministic Rules and Specialist Agents).
> Phase 9 is primarily a **code topology** change — it adds new Python modules
> inside the existing process rather than adding new infrastructure services.

---

## Infrastructure Baseline (Phases 1–8)

```mermaid
graph TD
    subgraph Host["Host"]
        subgraph App["Backend App Process :8001"]
            API_L["API Layer (FastAPI)"]
            CORE["Core (config, llm, redis, guardrails)"]
            RAG_L["RAG Layer (retriever, graph_store, sql_retrieval)"]
            MEM_L["Memory Layer (Phase 8)"]
        end

        subgraph Stores["Storage"]
            REDIS[("Redis :6379")]
            DB[("enterprise.db (SQLite)")]
            MEMDB[("memory.db (SQLite)")]
            VECS[("In-memory Vector/Graph Stores")]
        end
    end

    API_L --> CORE --> RAG_L
    MEM_L --> REDIS & MEMDB
    RAG_L --> DB & VECS
```

---

## P9-1: Rules Engine — New Module in App Process

`agents/rules.py` is a **pure Python module** with no I/O.  It reads from and writes to
in-memory Python dicts (`ResearchState`).  No new infrastructure is added.

```mermaid
graph TD
    subgraph Host2["Host"]
        subgraph App2["Backend App Process :8001"]
            CORE2["Core"]
            RAG2["RAG"]

            subgraph AgentsNEW["agents/  ← NEW P9-1"]
                RULES["rules.py\n(pure Python, no I/O)\napply_analysis_rules()\napply_decomposition_rules()\napply_routing_rules()"]
            end
        end
    end

    RULES -- "reads/writes" --> STATE["ResearchState dict\n(in-process Python object)"]

    note["No new infrastructure.\nRules run entirely in memory inside the app process."]
    style note fill:#fff9c4
    style AgentsNEW fill:#e8f5e9
```

**Data flow for routing rules:**
```
LLM.invoke(prompt) → raw JSON string
  → json.loads(raw) → Python dict
    → apply_routing_rules(sub_questions, state)
      → Python list mutation
        → state["sub_questions"] updated
```

---

## P9-2: SQL Agent — Wires Rules to SQL Retriever

`sql_agent.py` connects the rules engine output to the existing `SQLRetriever` from
Phase 6.  No new infrastructure; it re-uses the in-memory SQLite connection.

```mermaid
graph TD
    subgraph App3["App Process"]
        subgraph Agents3["agents/nodes/"]
            SQLA3["sql_agent.py ← NEW P9-2\nSQLAgent.run(sub_question)"]
        end

        subgraph Guardrails3["backend/app/core/guardrails.py"]
            VSQL3["validate_sql()"]
        end

        subgraph RAG3["rag/sql_retrieval.py"]
            RETR3["SQLRetriever\n• .retrieve(query)   — template path\n• .execute_raw(sql)  — validated LLM SQL path"]
        end
    end

    subgraph DB3[("SQLite :memory:\n(seeded at process start)")]
    end

    SQLA3 -- "template path" --> RETR3
    SQLA3 -- "LLM SQL path" --> VSQL3
    VSQL3 -- "passes" --> RETR3
    VSQL3 -- "blocks" --> ERR3["ValueError (logged)"]
    RETR3 --> DB3

    style Agents3 fill:#e8f5e9
    style Guardrails3 fill:#fff3e0
```

**Two-path architecture (defence in depth):**
- **Template path:** `SQLRetriever.retrieve()` → pre-validated SQL templates → safe
- **LLM path:** LLM SQL → `validate_sql()` → `SQLRetriever.execute_raw()` → safe
- Neither path ever touches the database without passing the validator

---

## P9-3: Graph Agent — Wires Rules to Graph Store

`graph_agent.py` connects to the existing `GraphStoreService` from Phase 6.  It calls
only the 4 typed traversal methods — the graph store's internal Cypher is never exposed.

```mermaid
graph TD
    subgraph App4["App Process"]
        subgraph Agents4["agents/nodes/"]
            GRAPHA4["graph_agent.py ← NEW P9-3\nGraphAgent.run(sub_question)"]
        end

        subgraph RAG4["rag/graph_store.py"]
            GS4["InMemoryGraphStore\nimplements GraphStoreService protocol"]
            T1_4["get_service_customers()"]
            T2_4["get_service_owners()"]
            T3_4["get_service_incidents()"]
            T4_4["get_related_decisions()"]
        end
    end

    subgraph GraphMem[("In-Memory Graph\n85 nodes, 260 edges")]
    end

    GRAPHA4 -- "calls one of 4 methods" --> T1_4 & T2_4 & T3_4 & T4_4
    T1_4 & T2_4 & T3_4 & T4_4 --> GS4 --> GraphMem

    BLOCKED4["❌ graph.execute_cypher(llm_query)\nNEVER called"]

    style Agents4 fill:#e8f5e9
    style BLOCKED4 fill:#ffcdd2
```

**Why typed traversals never expose the graph engine:**
- `InMemoryGraphStore` is an in-process dict — there IS no Cypher engine
- `Neo4jGraphStore` (production adapter) exposes only the same 4 methods
- Free-form Cypher access is architecturally impossible through this interface

---

## P9-4: Integration Protocols — Pluggable Document Sources

`integrations/protocols.py` adds the `DocumentSource` protocol.  The two adapters
differ only in where they read documents from, not in how they connect to the pipeline.

```mermaid
graph TD
    subgraph App5["App Process"]
        subgraph Integrations5["integrations/ ← NEW P9-4"]
            PROTO["DocumentSource Protocol\n(structural typing)"]
            MOCK5["MockDocumentSource\n(in-process Python list)"]
            FS5["FileSystemDocumentSource\n(reads local .md/.txt files)"]
        end

        subgraph RAG5["RAG Pipeline"]
            INGEST5["rag/ingest.py\nchunks and embeds documents"]
        end
    end

    subgraph External["External (filesystem)"]
        SAMPLEDOCS["sample_data/documents/\n15 .md files"]
    end

    MOCK5 -- "implement" --> PROTO
    FS5 -- "implement" --> PROTO
    FS5 -- "reads" --> SAMPLEDOCS
    PROTO -- "feeds documents to" --> INGEST5

    note5["MockDocumentSource: used in unit tests (zero I/O)\nFileSystemDocumentSource: used in make ingest and make demo"]
    style Integrations5 fill:#e8f5e9
    style note5 fill:#fff9c4
```

---

## Complete Phase 9 Module Topology

```mermaid
graph TD
    subgraph AppProcess["Backend App Process :8001"]
        subgraph API_T["API Layer\nbackend/app/api/"]
            AUTH_T["auth.py"]
            RES_T["research.py"]
        end

        subgraph Core_T["Core\nbackend/app/core/"]
            CFG["config.py"]
            LLM_T["llm.py"]
            GUARD_T["guardrails.py"]
            REDIS_T["redis.py"]
        end

        subgraph RAG_T["RAG\nrag/"]
            RETR_T["retriever.py"]
            SQL_T["sql_retrieval.py"]
            GS_T["graph_store.py"]
        end

        subgraph MEM_T["Memory\nmemory/"]
            MEMSVC["memory_service.py"]
        end

        subgraph AGENTS_T["Agents ← PHASE 9\nagents/"]
            RULES_T["rules.py"]
            subgraph Nodes_T["agents/nodes/"]
                SQLA_T["sql_agent.py"]
                GA_T["graph_agent.py"]
            end
        end

        subgraph INT_T["Integrations ← PHASE 9\nintegrations/"]
            PROTO_T["protocols.py"]
        end
    end

    API_T --> Core_T
    Core_T --> RAG_T
    AGENTS_T --> Core_T
    AGENTS_T --> RAG_T
    INT_T --> RAG_T
    MEM_T --> Core_T
```

**Import rule enforced:**
- `agents/` and `memory/` → import from `backend/app/core/` ✅
- `agents/` → import from `rag/` ✅
- `backend/app/core/` → must NOT import from `agents/` ❌ (would cause cycle)

---

## Key Infrastructure Decisions

| Decision | Infrastructure Impact |
|----------|----------------------|
| `agents/` and `integrations/` are top-level directories | Keeps agent code separate from HTTP layer; honours CLAUDE.md layer rules |
| SQLite stays in-memory for RAG (not data/enterprise.db) | Agents use the same seeded SQLite as Phase 6 — no extra DB file needed |
| Graph store stays in-process | No additional graph database service required for offline mode |
| `DocumentSource` as a protocol | Zero infrastructure change to add new sources; just implement the interface |
| Mock adapter ships in codebase | CI and demos never need external file access to test integration code |
