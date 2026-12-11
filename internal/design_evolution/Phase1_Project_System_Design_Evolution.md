# Phase 1 — Project System Design Evolution

> This document traces how the system design grows across the four sub-tasks of Phase 1.
> Each diagram shows the state of the architecture **at the end of that sub-task**.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview of Phase 1 (Runtime Skeleton)

Phase 1 lays the structural foundation. No business logic is written here — no AI, no retrieval, no
workflow. The purpose is to have a running server with correct configuration, observable health, a safe
test harness, and a reproducible developer workflow.

| Sub-Task | What It Adds |
|----------|-------------|
| P1-1 | Settings singleton, structured logging |
| P1-2 | FastAPI application factory, health endpoints, request-ID middleware |
| P1-3 | pytest conftest with offline fixtures (SQLite, fakeredis, in-memory stores, fake LLM) |
| P1-4 | Makefile, `.env.example`, README, project-level scaffolding |

---

## Design at P1-1 · Settings and Logging

At the end of P1-1, only the core layer exists. There is no HTTP server yet. This sub-task establishes
the configuration spine: every later module reads settings from one place.

```mermaid
flowchart TD
    subgraph core ["backend/app/core/"]
        CFG["config.py\nSettings (Pydantic BaseSettings)\n@lru_cache"]
        LOG["logging.py\nStructuredLogger\nJSON in prod / text in dev"]
    end

    ENV[".env file\nLLM_PROVIDER, VECTOR_STORE,\nGRAPH_STORE, SECRET_KEY, ..."]

    ENV -->|"os.environ + dotenv"| CFG
    CFG -->|"provides settings to"| LOG
```

### Key design decisions at this stage

| Decision | Why |
|----------|-----|
| `@lru_cache` on `get_settings()` | Settings object is created once and reused. No repeated file I/O. |
| Pydantic `BaseSettings` | Type-checked, with default values. Bad config fails at startup, not at runtime. |
| JSON format in production | Log aggregation tools (Datadog, CloudWatch) parse JSON. Human-readable text in dev. |

---

## Design at P1-2 · Health Routes and Request-ID Middleware

P1-2 creates the FastAPI application and the two most important infrastructure endpoints. The design
now has a runnable HTTP server for the first time.

```mermaid
flowchart TD
    subgraph client ["HTTP Client (curl / browser)"]
        C1["GET /health/live"]
        C2["GET /health/ready"]
        C3["Any other request"]
    end

    subgraph middleware ["Middleware stack (applied in order)"]
        MW1["RequestContextMiddleware\n- generates X-Request-ID UUID\n- injects into headers + logging context"]
    end

    subgraph api ["backend/app/api/"]
        H1["health.py\n/health/live → 200 {status: ok}"]
        H2["health.py\n/health/ready → checks all stores\n200 ready | 206 degraded | 503 down"]
    end

    subgraph core ["backend/app/core/"]
        CFG["config.py (from P1-1)"]
        LOG["logging.py (from P1-1)"]
    end

    C1 --> MW1 --> H1
    C2 --> MW1 --> H2
    C3 --> MW1

    H2 -->|"reads"| CFG
    MW1 -->|"enriches log entries"| LOG
```

### Health check decision tree

```mermaid
flowchart LR
    start["GET /health/ready"]
    db{DB reachable?}
    redis{Redis reachable?}
    vec{Vector store up?}
    graph{Graph store up?}
    llm{LLM provider up?}
    all_ok["200 ready"]
    degraded["206 degraded\n(partial service)"]
    down["503 down\n(critical failure)"]

    start --> db
    db -->|"no"| down
    db -->|"yes"| redis
    redis -->|"yes or fakeredis"| vec
    vec -->|"yes or memory"| graph
    graph -->|"yes or memory"| llm
    llm -->|"yes or fake"| all_ok
    redis -->|"hard fail"| degraded
    vec -->|"hard fail"| degraded
    graph -->|"hard fail"| degraded
```

### Key design decisions at this stage

| Decision | Why |
|----------|-----|
| Two endpoints: `/live` vs `/ready` | Kubernetes uses liveness (is it running?) separately from readiness (can it serve traffic?). |
| `206 Degraded` instead of `503 Down` for non-critical stores | The system keeps serving requests on working stores. Only the database going down is fatal. |
| `X-Request-ID` added in middleware, not in route handlers | Every single response gets it automatically, with no developer effort per route. |
| UUID v4 for request IDs | Globally unique with no coordination. Safe to generate anywhere. |

---

## Design at P1-3 · Offline Pytest Harness

P1-3 adds the test infrastructure. No production code changes — this is entirely about making tests
fast, free, and runnable with zero external services.

```mermaid
flowchart TD
    subgraph test_runner ["pytest (make test)"]
        CF["tests/conftest.py\nroot conftest — all fixtures"]
    end

    subgraph fixtures ["Fixtures (scope: session or function)"]
        F1["settings_override\nLLM_PROVIDER=fake\nVECTOR_STORE=memory\nGRAPH_STORE=memory"]
        F2["sqlite_db\nSQLAlchemy engine → enterprise.db in /tmp"]
        F3["fake_redis\nfakeredis.aioredis — in-process Redis clone"]
        F4["memory_vector_store\nin-memory VectorStoreService"]
        F5["memory_graph_store\nin-memory GraphStoreService"]
        F6["fake_llm\nscripted responses — no API key needed"]
        F7["test_client\nhttpx.AsyncClient against the FastAPI app"]
    end

    subgraph real_services_replaced ["Real Services (NOT used in tests)"]
        R1["PostgreSQL"]
        R2["Redis"]
        R3["Qdrant"]
        R4["Neo4j"]
        R5["OpenAI / Anthropic / ..."]
    end

    CF --> F1 & F2 & F3 & F4 & F5 & F6 & F7

    F1 -.->|"replaces"| R5
    F2 -.->|"replaces"| R1
    F3 -.->|"replaces"| R2
    F4 -.->|"replaces"| R3
    F5 -.->|"replaces"| R4
```

### Fixture dependency graph

```mermaid
flowchart LR
    settings_override --> sqlite_db
    settings_override --> fake_redis
    settings_override --> memory_vector_store
    settings_override --> memory_graph_store
    settings_override --> fake_llm

    sqlite_db --> test_client
    fake_redis --> test_client
    memory_vector_store --> test_client
    memory_graph_store --> test_client
    fake_llm --> test_client
```

### Key design decisions at this stage

| Decision | Why |
|----------|-----|
| `settings_override` fixture uses `monkeypatch` | Isolates config changes to the test; no cross-test bleed. |
| `scope="session"` for heavy fixtures (DB, graph store) | Created once per test run, not once per test — much faster. |
| `scope="function"` for Redis | Each test gets a clean slate; avoids state leakage between tests. |
| All five real services replaced by stand-ins | `make test` works on any laptop, offline, with no cost. |

---

## Design at P1-4 · Makefile, .env.example, README (Full Phase 1 Picture)

P1-4 adds the developer-facing scaffolding. The architecture itself does not change — this sub-task
is about making the existing architecture accessible and reproducible.

### Complete Phase 1 Architecture

```mermaid
flowchart TD
    subgraph developer ["Developer Workflow"]
        ENV_EX[".env.example\ntemplate — never committed"]
        ENV[".env\npopulated by developer"]
        MK["Makefile\nmake setup / demo / backend / test / ingest"]
        RMD["README.md\nquick start and project overview"]
    end

    subgraph app ["FastAPI Application (backend/app/)"]
        subgraph core_layer ["core/"]
            CFG["config.py\nSettings singleton"]
            LOG["logging.py\nStructuredLogger"]
        end

        subgraph api_layer ["api/"]
            HEALTH["health.py\n/health/live\n/health/ready"]
        end

        subgraph middleware_layer ["middleware/"]
            REQCTX["request_context.py\nX-Request-ID injection"]
        end

        MAIN["main.py\nFastAPI app factory\nlifespan hook"]
    end

    subgraph test_layer ["tests/"]
        CONF["conftest.py\noffline fixtures"]
        UNIT["unit/ api/ rag/\n(added in later phases)"]
    end

    ENV_EX -->|"copied to"| ENV
    ENV -->|"read by"| CFG

    MK -->|"make setup"| ENV
    MK -->|"make backend"| MAIN
    MK -->|"make test"| CONF

    MAIN --> CFG
    MAIN --> HEALTH
    MAIN --> REQCTX
    HEALTH --> CFG
    REQCTX --> LOG
```

### File map at the end of Phase 1

```mermaid
mindmap
  root((NovaEnterprise))
    backend
      app
        core
          config.py
          logging.py
        api
          health.py
        middleware
          request_context.py
        main.py
    tests
      conftest.py
    .env.example
    .env
    Makefile
    README.md
    pyproject.toml
    requirements.txt
```

---

## Design Principles Established in Phase 1

These patterns are introduced here and **must not be broken in any later phase**.

```mermaid
flowchart LR
    P1["Phase 1 Principles"]

    P1 --> A["Single config source\nAll settings flow from config.py"]
    P1 --> B["Offline-first\nEvery test runs with no network or API key"]
    P1 --> C["Graceful degradation\nPartial failure = degraded, not crash"]
    P1 --> D["Traceable requests\nX-Request-ID in every response"]
    P1 --> E["Structured logs\nMachine-parseable JSON in production"]

    A -.->|"relied on by"| F["Every later module"]
    B -.->|"enforced by"| G["conftest.py fixtures"]
    C -.->|"enforced by"| H["health.py /ready logic"]
    D -.->|"enforced by"| I["RequestContextMiddleware"]
    E -.->|"relied on by"| J["Observability (Phase 11)"]
```

---

## Evolution Summary

| Sub-task | What Exists | Runs? | Testable? |
|----------|------------|-------|-----------|
| Before Phase 1 | Empty repo, design docs only | No | No |
| After P1-1 | Config + Logging modules | No (no server) | Unit tests only |
| After P1-2 | Full FastAPI app + health + middleware | Yes (skeleton) | API tests for health |
| After P1-3 | Offline test harness wired up | Yes | Full offline suite |
| After P1-4 | Makefile + .env.example + README | Yes, one command | Yes, one command |
