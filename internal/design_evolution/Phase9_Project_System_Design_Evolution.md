# Phase 9 — Project System Design Evolution

> This document traces how the system design grows across the four sub-tasks of Phase 9.
> Each diagram shows the state of the architecture **at the end of that sub-task**.

---

## Overview of Phase 9 (Deterministic Rules and Specialist Agents)

Phase 9 adds the decision-making and specialist execution layer.  The RAG pipeline
(Phase 6) can retrieve data; Phase 9 adds the intelligence to decide *what* to retrieve
and *how* to execute specialist queries.

| Sub-Task | What It Adds |
|----------|-------------|
| P9-1 | `agents/rules.py` — deterministic analysis, decomposition, routing rules |
| P9-2 | `agents/nodes/sql_agent.py` — SQL specialist with validate-then-execute |
| P9-3 | `agents/nodes/graph_agent.py` — Graph specialist with typed traversals only |
| P9-4 | `integrations/protocols.py` — `DocumentSource` protocol + 2 mock adapters |

---

## System State Inherited from Phase 8

After Phase 8 the system has memory and all the retrieval infrastructure.  What is
still missing is the routing and dispatch logic.

```mermaid
flowchart TD
    subgraph Data["Data Stores + RAG (Phases 2-6)"]
        VSTORE[(Vector Store)]
        DB[(SQLite)]
        GRAPH[(Graph Store)]
    end

    subgraph RAG["RAG Pipeline (Phase 6)"]
        VRETR[Vector Retriever]
        SQLRETR[SQL Retriever]
        GRETR[Graph Retriever]
    end

    subgraph Safety["Guardrails (Phase 7)"]
        GUARD[SQL + Injection + Output + Secrets]
    end

    subgraph Memory["Memory Service (Phase 8)"]
        MEM[MemoryService]
    end

    RAG --> Data
    GUARD --> RAG
    MEM -. "context" .-> GUARD

    note["Gap: nothing decides which retriever to call for which question"]
    style note fill:#fff9c4
```

---

## P9-1: Deterministic Rules Engine Added

`agents/rules.py` adds three rule functions that run on top of LLM output.
They guarantee correct entity extraction, decomposition, and strategy routing
regardless of LLM provider or quality.

```mermaid
flowchart TD
    subgraph agents["agents/rules.py — NEW P9-1"]
        ANALYSIS["apply_analysis_rules(state)\n• entity extraction\n• time range parsing\n• relationship flags"]
        DECOMP["apply_decomposition_rules(state)\n• cap at MAX_SUBQUESTIONS\n• dedup by text\n• assign missing ids"]
        ROUTING["apply_routing_rules(sub_questions, state)\n• relationship → graph\n• aggregation → sql\n• policy/doc → vector\n• unknown → hybrid"]
    end

    subgraph LLM["LLM Output (Phase 5)"]
        LLM_OUT["LLM analysis result\n(may have errors)"]
    end

    subgraph Final["Corrected State"]
        STATE["Guaranteed-correct\nentities, time_range,\nneeds_relationships,\nstrategy per sub-question"]
    end

    LLM_OUT --> ANALYSIS
    LLM_OUT --> DECOMP
    LLM_OUT --> ROUTING
    ANALYSIS --> STATE
    DECOMP --> STATE
    ROUTING --> STATE

    style agents fill:#fff3e0
    style STATE fill:#c8e6c9
```

**Routing override priority (first match wins):**
1. Relationship keywords → "graph" (owns, impacted, affected, owned by…)
2. Aggregation keywords → "sql" (how many, count, total…)
3. Document keywords → "vector" (policy, postmortem, ADR…)
4. `needs_relationships == True` + strategy "vector" → escalate to "hybrid"
5. Otherwise: keep LLM-assigned strategy

---

## P9-2: SQL Specialist Agent Added

`agents/nodes/sql_agent.py` adds a specialist that executes validated SQL for
sub-questions routed to the "sql" strategy.  It wraps the `SQLRetriever` from Phase 6
and adds optional LLM-generated SQL that is always validated first.

```mermaid
flowchart TD
    subgraph agents["agents/nodes/sql_agent.py — NEW P9-2"]
        SQLAGENT["SQLAgent.run(sub_question)"]
        STEP1["Step 1: SQLRetriever.retrieve(query)\n(template-based, always safe)"]
        STEP2["Step 2: (optional) LLM generates SQL\n→ validate_sql() → execute_raw()"]
    end

    subgraph Safety["Guardrails (Phase 7)"]
        VSQL["validate_sql()\nblocks DML, semicolons, non-allowlisted tables"]
    end

    subgraph RAG6["RAG (Phase 6)"]
        SQLRETR["SQLRetriever\ntemplated queries"]
    end

    subgraph DB[(SQLite)]
    end

    SQLAGENT --> STEP1 --> SQLRETR --> DB
    SQLAGENT --> STEP2 --> VSQL
    VSQL -- passes --> DB
    VSQL -- blocks --> ERR[ValueError logged]

    style agents fill:#fff3e0
    style VSQL fill:#ffe0b2
```

**Safety invariant:** `execute_raw()` calls `validate_sql()` internally as a defence-in-depth measure.  Even if a caller skips the outer validation, the inner call protects the database.

---

## P9-3: Graph Specialist Agent Added

`agents/nodes/graph_agent.py` adds a specialist for graph traversal sub-questions.
It maps sub-question text to one of 4 typed traversals — free-form Cypher is never
executed (CLAUDE.md invariant 2).

```mermaid
flowchart TD
    subgraph agents["agents/nodes/graph_agent.py — NEW P9-3"]
        GRAPHAGENT["GraphAgent.run(sub_question)"]
        SELECT["_select_traversal(text)\nkeyword → traversal name"]
        EXTRACT["_extract_service(text)\nservice name from text"]
    end

    subgraph Traversals["Typed traversals (Phase 6 GraphStoreService)"]
        T1["get_service_customers(service)"]
        T2["get_service_owners(service)"]
        T3["get_service_incidents(service)"]
        T4["get_related_decisions(service)"]
    end

    subgraph GRAPH[(Graph Store)]
    end

    GRAPHAGENT --> SELECT
    GRAPHAGENT --> EXTRACT
    SELECT --> T1 & T2 & T3 & T4
    T1 & T2 & T3 & T4 --> GRAPH

    BLOCKED["❌ Free-form LLM Cypher\nnever executes"]

    style agents fill:#fff3e0
    style BLOCKED fill:#ffcdd2
    style Traversals fill:#e8f5e9
```

**Traversal selection (keyword priority):**
| Keywords | Traversal |
|----------|-----------|
| customer, client, impacted, affected | get_service_customers |
| team, own, responsible | get_service_owners |
| incident, outage, failure | get_service_incidents |
| decision, adr, postmortem, prevent | get_related_decisions |
| (default) | get_service_incidents |

---

## P9-4: Integration Protocols Complete — Full Phase 9 Architecture

`integrations/protocols.py` adds the `DocumentSource` protocol and two adapters.
This completes Phase 9.

```mermaid
flowchart TD
    subgraph Phase9["Phase 9 — Complete Architecture"]
        subgraph Rules["agents/rules.py"]
            RR["apply_analysis_rules\napply_decomposition_rules\napply_routing_rules"]
        end

        subgraph Agents["agents/nodes/"]
            SQLA["SQLAgent\n(validate-then-execute)"]
            GRAPHA["GraphAgent\n(typed traversals only)"]
        end

        subgraph Integrations["integrations/protocols.py — NEW P9-4"]
            DS["DocumentSource Protocol\n• list_documents()\n• fetch(doc_id)"]
            MOCK["MockDocumentSource\n(test adapter)"]
            FS["FileSystemDocumentSource\n(sample_data/documents/)"]
        end
    end

    subgraph RAG["RAG Pipeline (Phase 6)"]
        VRETR["HybridRetriever"]
        SQLRETR2["SQLRetriever"]
        GRAPHSTORE["GraphStoreService"]
    end

    RR -- "routing decisions" --> SQLA & GRAPHA & VRETR
    SQLA --> SQLRETR2
    GRAPHA --> GRAPHSTORE
    MOCK & FS -- "implement" --> DS
    DS -- "feeds" --> VRETR

    style Phase9 fill:#fff3e0
    style DS fill:#ffe0b2
    style MOCK fill:#c8e6c9
    style FS fill:#c8e6c9
```

---

## Key Design Decisions

| Decision | Why |
|----------|-----|
| Rules run AFTER the LLM, not instead of it | LLM handles natural language flexibility; rules handle correctness guarantees |
| SQLAgent validates twice (outer + inner) | Defence in depth; a future caller might skip the outer check |
| GraphAgent uses only 4 typed traversals | CLAUDE.md invariant 2: free-form Cypher is a security risk |
| DocumentSource is a Protocol (not an ABC) | Structural typing — any class with the right methods works; no inheritance needed |
| Mock adapter ships with the codebase | Tests and demos run offline without requiring a real external source |
