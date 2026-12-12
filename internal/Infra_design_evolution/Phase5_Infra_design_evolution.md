# Phase 5 — Infrastructure and Component Wiring Design Evolution

> This document explains the infrastructure wiring, component routing, and networking introduced
> or changed during Phase 5. Each sub-task is illustrated with a Mermaid diagram.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview

Phase 5 adds **no new network components, containers, or ports**. The FastAPI process, SQLite,
and fakeredis are unchanged from Phase 4. What changes is entirely **inside the FastAPI process**:
a new Python module (`llm.py`) is loaded, and a new schemas module (`common.py`) defines shared
data types.

However, Phase 5 introduces an important **new class of external dependency**: real AI providers
(OpenAI, Anthropic, AWS Bedrock, etc.). These are optional in development but central in production.
The infrastructure discussion in this document focuses on how those external connections are
managed — and how the system avoids them in offline mode.

---

## Infrastructure State Inherited from Phase 4

```mermaid
flowchart TD
    subgraph host ["Developer machine"]
        subgraph backend ["FastAPI process — port 8001"]
            MAIN["main.py · app factory"]
            subgraph mw ["Middleware stack"]
                RCM["RequestContextMiddleware"]
                AUM["AuditMiddleware"]
                RLM["RateLimitMiddleware"]
            end
            subgraph routes ["Routes"]
                HR["/health/*"]
                AR["/api/v1/auth/*"]
                BR["/api/v1/customers\n/incidents\n/decisions\n/graph/entities"]
                RR["/api/v1/research/*"]
            end
        end
        subgraph stores ["Backing stores"]
            DB["SQLite\ndata/enterprise.db"]
            FR["fakeredis\nin-process"]
        end
    end

    BROWSER["Browser / curl"] -->|"HTTP :8001"| backend
    RLM -->|"rate counters"| FR
    AUM -->|"audit log"| DB
    BR -->|"seed data reads"| DB
    RR -->|"session reads/writes"| DB
```

---

## P5-1 · LLM Provider Abstraction — Infrastructure Impact

### What changes inside the process

A new module `backend/app/core/llm.py` is loaded. It registers **lazily** — the provider's package
is not imported until `get_llm()` or `get_embedding_model()` is first called.

In offline mode (`LLM_PROVIDER=fake`), **no external connection is ever opened**.

```mermaid
flowchart TD
    subgraph backend ["FastAPI process — port 8001"]
        CFG["config.py\nllm_provider = 'fake'"]

        subgraph core_new ["core/ — new module"]
            LLM["llm.py\nget_llm()\nget_embedding_model()"]
        end

        CFG -->|"reads provider key"| LLM

        subgraph lazy ["Lazy import — only if provider ≠ fake"]
            OAI["langchain-openai\n(not installed by default)"]
            ANT["langchain-anthropic"]
            AWS["langchain-aws"]
            GCP["langchain-google-vertexai"]
            COH["langchain-cohere"]
            HF["langchain-huggingface"]
        end

        LLM -.->|"lazy import\nonly when needed"| lazy
    end

    subgraph external ["External AI APIs  (PRODUCTION ONLY)"]
        OAIAPI["api.openai.com\n:443 TLS"]
        ANTAPI["api.anthropic.com\n:443 TLS"]
        AWSAPI["bedrock.amazonaws.com\n:443 TLS"]
        GCPAPI["us-central1-aiplatform.googleapis.com\n:443 TLS"]
    end

    OAI -.->|"HTTPS when configured"| OAIAPI
    ANT -.->|"HTTPS when configured"| ANTAPI
    AWS -.->|"HTTPS when configured"| AWSAPI
    GCP -.->|"HTTPS when configured"| GCPAPI

    style external fill:#fff3cd,stroke:#ffc107
    style lazy fill:#f0f0f0,stroke:#999
```

### Key wiring point: environment variable routing

The provider selection is a **runtime routing decision** made inside `get_llm()`. No code path
outside `llm.py` ever imports a provider directly. This means:
- Adding a new provider = one new `if` block in `llm.py`
- Switching providers = change one env var, restart

```mermaid
flowchart LR
    ENV["LLM_PROVIDER=\nfake|openai|anthropic\n|azure|bedrock|vertex\n|cohere|huggingface"]
    GETLLM["get_llm()\nswitch on provider"]
    FAKE["FakeLLM\n(built-in)"]
    REAL["Real provider\n(lazy import)"]

    ENV -->|"reads"| GETLLM
    GETLLM -->|"provider==fake"| FAKE
    GETLLM -->|"provider==openai etc."| REAL
    REAL -->|"HTTPS outbound"| EXT["AI Provider API"]
```

---

## P5-2 · Fake LLM and Fake Embeddings — Infrastructure Impact

### No new network connections — entirely in-process

The `FakeLLM` and `FakeEmbeddings` classes run **entirely inside the Python interpreter**. No
subprocess is spawned, no network socket is opened.

```mermaid
flowchart TD
    subgraph backend ["FastAPI process — port 8001"]
        subgraph llm_module ["llm.py"]
            subgraph fakellm ["FakeLLM  (in-process)"]
                PICK["_pick_fake_response(prompt)\nkeyword match on prompt text"]
                SCRIPTS["Scripted response dict\n8 canned JSON responses"]
                PICK -->|"returns"| SCRIPTS
            end

            subgraph fakeemb ["FakeEmbeddings  (in-process)"]
                SHA["hashlib.sha256(text)\nstandard library — no ML package"]
                NORM["unit-normalise\n÷ magnitude"]
                VEC["1,536-dim float vector"]
                SHA --> NORM --> VEC
            end
        end
    end

    WF_NODE["Workflow node\n(any prompt)"] -->|"invoke(prompt)"| PICK
    RAG["RAG ingest / retrieval\n(Phase 6)"] -->|"embed_query(text)"| SHA
```

### Offline mode: full wiring picture

In offline mode every component stays within the developer machine. No outbound connection is made.

```mermaid
flowchart TD
    subgraph devmachine ["Developer machine — offline"]
        subgraph backend ["FastAPI :8001"]
            LLM["llm.py\nFakeLLM + FakeEmbeddings"]
            ROUTES["API routes"]
            MW["Middleware stack"]
        end
        subgraph stores ["Backing stores"]
            DB["SQLite"]
            FR["fakeredis (in-process)"]
        end
        TESTS["pytest\ntests/unit/\ntests/api/"]
    end

    TESTS -->|"TestClient — no HTTP"| backend
    ROUTES -->|"reads/writes"| DB
    MW -->|"rate counters"| FR
    ROUTES -->|"get_llm()"| LLM
```

---

## P5-3 · Evidence Schema and ResearchState — Infrastructure Impact

Schemas are pure Python data types — no I/O, no network, no new files on disk.

### How schemas wire the layers together

```mermaid
flowchart TD
    subgraph schemas_new ["backend/app/schemas/common.py  ← NEW"]
        EV["Evidence\nid · source_type · locator\ncontent · score · metadata"]
        SQ["SubQuestion\nid · text · strategy · evidence"]
        RS["ResearchState\n(TypedDict)\nall workflow fields"]
        STR["StrategyEnum\nvector|sql|graph|hybrid"]
    end

    subgraph future_consumers ["Future layers (Phase 6–11)"]
        RAG["rag/retriever.py\nreturns list[Evidence]"]
        SQL_RET["rag/sql_retrieval.py\nreturns list[Evidence]"]
        GR_RET["rag/graph_store.py\nreturns list[Evidence]"]
        NODES["agents/nodes/*.py\nread/write ResearchState"]
        GRAPH["agents/graph.py\nStateGraph(ResearchState)"]
    end

    EV --> RAG
    EV --> SQL_RET
    EV --> GR_RET
    RS --> NODES
    RS --> GRAPH
    SQ --> NODES
    STR --> NODES
```

### Evidence as the cross-layer contract

The `Evidence` model is a **data contract between layers**. The retrieval layer (RAG, SQL, Graph)
produces it. The agent layer (verify, synthesise, cite) consumes it. Neither layer depends on the
other's internals.

```mermaid
flowchart LR
    subgraph retrieval ["Retrieval layer"]
        V["Vector search\nrag/retriever.py"]
        S["SQL query\nrag/sql_retrieval.py"]
        G["Graph traversal\nrag/graph_store.py"]
    end

    subgraph contract ["Data contract (Phase 5)"]
        EV["Evidence\n{id, source_type,\nlocator, content,\nscore, metadata}"]
    end

    subgraph agents ["Agent layer"]
        COLL["collect_evidence\n(merge + dedupe)"]
        VERIFY["verify_evidence\n(check claims)"]
        SYNTH["synthesize_answer\n(write [n] citations)"]
    end

    V -->|"list[Evidence]"| EV
    S -->|"list[Evidence]"| EV
    G -->|"list[Evidence]"| EV
    EV --> COLL --> VERIFY --> SYNTH
```

---

## Full Infrastructure Picture After Phase 5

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
                LLM["llm.py ← NEW\nFakeLLM · FakeEmbeddings"]
            end
            subgraph schemas_layer ["schemas/"]
                COMMON["common.py ← NEW\nEvidence · ResearchState"]
                BROWSE_SCH["browse.py"]
                RESEARCH_SCH["research.py"]
            end
            subgraph api_layer ["api/"]
                HEALTH["/health/*"]
                AUTH["/api/v1/auth/*"]
                BROWSE["/api/v1/customers\n/incidents/decisions\n/graph/entities"]
                RESEARCH["/api/v1/research/*"]
            end
        end
        subgraph stores ["Backing stores"]
            DB["SQLite"]
            FR["fakeredis"]
        end
    end

    subgraph cloud ["Cloud — PRODUCTION ONLY"]
        AI_API["AI Provider API\n(OpenAI / Anthropic\n/ Bedrock / Vertex…)"]
        PG["PostgreSQL"]
        QDRANT["Qdrant Cloud"]
        NEO4J["Neo4j Aura"]
        REDIS_PROD["Redis Cloud"]
    end

    BROWSER["Browser / curl"] -->|"HTTP :8001"| MAIN
    MAIN --> mw --> core
    MAIN --> api_layer
    api_layer --> schemas_layer
    CFG -->|"provider=fake"| LLM
    LLM -.->|"HTTPS (prod only)"| AI_API
    RESEARCH --> DB
    BROWSE --> DB
    mw --> FR
    AUM --> DB

    DB -.->|"replaced by"| PG
    FR -.->|"replaced by"| REDIS_PROD

    style cloud fill:#fff3cd,stroke:#ffc107
```

### Summary of infrastructure changes by sub-task

| Sub-task | New process | New port | New network connection | New files on disk |
|----------|-------------|----------|----------------------|-------------------|
| P5-1 | No | No | Optional (real providers only) | `backend/app/core/llm.py` |
| P5-2 | No | No | None | (inside llm.py) |
| P5-3 | No | No | None | `backend/app/schemas/common.py` |

**All Phase 5 changes are code-only.** The infrastructure topology — one process, one SQLite file,
one fakeredis instance — is identical to Phase 4.
