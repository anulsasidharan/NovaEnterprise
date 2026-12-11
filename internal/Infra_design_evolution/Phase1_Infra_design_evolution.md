# Phase 1 — Infrastructure Design Evolution

> This document explains the infrastructure wiring, component routing, and networking
> introduced in Phase 1 (Runtime Skeleton). Each sub-task is illustrated with Mermaid diagrams
> and plain-language explanations.
>
> **Scope of Phase 1 infrastructure:** No Docker Compose yet (that is Phase 14). Phase 1
> infrastructure is the *process model* — how the Python application starts, what it listens on,
> and how its internal layers communicate via function calls and dependency injection.

---

## 1. What "Infrastructure" Means in Phase 1

In later phases, infrastructure means containers, networks, and cloud services. In Phase 1, it means:

- **Process routing**: which file starts the server, what port it listens on.
- **Middleware ordering**: which layer wraps which.
- **Dependency wiring**: how config reaches logging, how logging reaches routes, how the test harness replaces everything real.
- **Environment propagation**: how `.env` values flow from disk into running code.

---

## Infrastructure at P1-1 · Config and Logging

### Environment → Config → Logger wiring

```mermaid
flowchart TD
    subgraph disk ["File System"]
        ENV_FILE[".env\n(never in git)"]
        ENV_EX[".env.example\n(template, in git)"]
    end

    subgraph process ["Python Process"]
        subgraph core ["backend/app/core/"]
            CFG["config.py\nclass Settings(BaseSettings)\n@lru_cache → get_settings()"]
            LOG["logging.py\nget_logger(name)\nOutputs JSON or plain text"]
        end
    end

    subgraph env_vars ["OS Environment Variables"]
        OSENV["LLM_PROVIDER=fake\nVECTOR_STORE=memory\nGRAPH_STORE=memory\nSECRET_KEY=...\nMAX_SUBQUESTIONS=4\netc."]
    end

    ENV_FILE -->|"python-dotenv loads"| OSENV
    ENV_EX -.->|"developer copies"| ENV_FILE
    OSENV -->|"Pydantic BaseSettings reads"| CFG
    CFG -->|"log_level, environment"| LOG
```

### Config value flow — detailed

```mermaid
sequenceDiagram
    participant DEV as Developer
    participant ENV as .env file
    participant OS as OS Env Vars
    participant CFG as config.py (Settings)
    participant ANY as Any module

    DEV->>ENV: edit LLM_PROVIDER=openai
    Note over ENV: file on disk

    CFG->>OS: python-dotenv loads .env at import time
    OS-->>CFG: LLM_PROVIDER="openai"

    ANY->>CFG: get_settings()
    CFG-->>ANY: Settings(llm_provider="openai", ...)
    Note over CFG: @lru_cache: second call returns<br/>same object instantly
```

### Why `@lru_cache`?

```mermaid
flowchart LR
    subgraph without_cache ["Without @lru_cache"]
        R1["Request 1 → reads .env → creates Settings"]
        R2["Request 2 → reads .env → creates Settings"]
        R3["Request 3 → reads .env → creates Settings"]
    end

    subgraph with_cache ["With @lru_cache"]
        S["Startup → reads .env → creates Settings once"]
        C["All requests → return cached object"]
        S --> C
    end
```

---

## Infrastructure at P1-2 · FastAPI App, Health Routes, Middleware

### Application startup sequence

```mermaid
sequenceDiagram
    participant CLI as make backend (uvicorn)
    participant MAIN as main.py
    participant MW as Middleware Stack
    participant ROUTER as APIRouter
    participant DB as Database (SQLite)
    participant CFG as config.py

    CLI->>MAIN: uvicorn backend.app.main:app --port 8001
    MAIN->>CFG: get_settings() — load all config
    MAIN->>MW: app.add_middleware(RequestContextMiddleware)
    MAIN->>ROUTER: app.include_router(health_router)
    Note over MAIN: lifespan context manager runs

    MAIN->>DB: create_tables() — ensure schema exists
    Note over MAIN: app is now READY to accept requests

    CLI-->>MAIN: Ctrl-C (shutdown)
    Note over MAIN: lifespan cleanup runs
```

### Middleware stack and request path

```mermaid
flowchart TD
    subgraph outside ["External world"]
        REQ["HTTP Request\ncurl / browser / test client"]
    end

    subgraph app ["FastAPI App (:8001)"]
        subgraph mw_stack ["Middleware (applied outermost → innermost)"]
            MW1["RequestContextMiddleware\n1. Read X-Request-ID header\n   (or generate new UUID v4)\n2. Store in contextvars\n3. Add to response headers\n4. Add to every log entry in this request"]
        end

        subgraph router ["Routers"]
            H_LIVE["GET /health/live\n→ 200 {status: ok}"]
            H_READY["GET /health/ready\n→ checks all stores"]
        end
    end

    REQ --> MW1
    MW1 --> H_LIVE
    MW1 --> H_READY
    H_LIVE -->|"response"| MW1
    H_READY -->|"response"| MW1
    MW1 -->|"adds X-Request-ID header"| REQ
```

### Health endpoint internal routing

```mermaid
flowchart TD
    REQ["GET /health/ready"]

    subgraph health_router ["api/health.py"]
        CHECK["run_checks()"]
        DB_CHK["check_database()\nSELECT 1"]
        REDIS_CHK["check_redis()\nPING"]
        VEC_CHK["check_vector_store()\ncount()"]
        GRAPH_CHK["check_graph_store()\nnode_count()"]
        LLM_CHK["check_llm()\nget_llm() info"]
    end

    subgraph result_assembly ["Aggregate result"]
        ALL_OK{"All checks\npassed?"}
        ANY_FAIL{"Any check\nfailed?"}
        RESP_200["200 ready"]
        RESP_206["206 degraded"]
        RESP_503["503 down\n(DB failed)"]
    end

    REQ --> CHECK
    CHECK --> DB_CHK & REDIS_CHK & VEC_CHK & GRAPH_CHK & LLM_CHK

    DB_CHK -->|fail| RESP_503
    DB_CHK -->|pass| ALL_OK
    REDIS_CHK & VEC_CHK & GRAPH_CHK & LLM_CHK --> ANY_FAIL

    ALL_OK -->|"all pass"| RESP_200
    ANY_FAIL -->|"some fail"| RESP_206
```

### X-Request-ID propagation

```mermaid
sequenceDiagram
    participant CLIENT as Client
    participant MW as RequestContextMiddleware
    participant HANDLER as Route Handler
    participant LOG as StructuredLogger

    CLIENT->>MW: GET /health/ready\n(no X-Request-ID header)

    MW->>MW: generate UUID v4\n"req-9f3a2b1c-..."
    MW->>MW: store in contextvars.ContextVar

    MW->>HANDLER: forward request

    HANDLER->>LOG: logger.info("Health check started")
    LOG->>LOG: reads ContextVar → adds\n"request_id": "req-9f3a2b1c-..."

    HANDLER-->>MW: 200 response
    MW-->>CLIENT: response +\nX-Request-ID: req-9f3a2b1c-...
```

---

## Infrastructure at P1-3 · Offline Test Harness

### Real vs test infrastructure comparison

```mermaid
flowchart LR
    subgraph production ["Production Infrastructure"]
        PROD_PG["PostgreSQL\n(persistent, remote)"]
        PROD_RD["Redis\n(persistent, remote)"]
        PROD_QD["Qdrant vector DB\n(remote)"]
        PROD_N4["Neo4j graph DB\n(remote)"]
        PROD_LLM["Real LLM API\n(OpenAI / Anthropic / ...)"]
    end

    subgraph test_infra ["Test Infrastructure (all in-process)"]
        TEST_SQ["SQLite\n(temp file, /tmp/test.db)"]
        TEST_FRD["fakeredis\n(in-memory, no network)"]
        TEST_MV["MemoryVectorStore\n(Python dict)"]
        TEST_MG["MemoryGraphStore\n(Python dict)"]
        TEST_FLLM["FakeLLM\n(scripted responses)"]
    end

    PROD_PG -.->|"replaced by"| TEST_SQ
    PROD_RD -.->|"replaced by"| TEST_FRD
    PROD_QD -.->|"replaced by"| TEST_MV
    PROD_N4 -.->|"replaced by"| TEST_MG
    PROD_LLM -.->|"replaced by"| TEST_FLLM
```

### How pytest fixtures inject the test infrastructure

```mermaid
sequenceDiagram
    participant PYTEST as pytest runner
    participant CONF as conftest.py
    participant APP as FastAPI app
    participant TEST as test_*.py

    PYTEST->>CONF: collect fixtures
    CONF->>CONF: settings_override fixture\npatches env vars:\nLLM_PROVIDER=fake\nVECTOR_STORE=memory\nGRAPH_STORE=memory

    CONF->>APP: create test app with patched settings
    CONF->>CONF: build test_client\n(httpx.AsyncClient → TestApp)

    PYTEST->>TEST: run test function
    TEST->>CONF: request test_client fixture
    CONF-->>TEST: return pre-wired client

    TEST->>APP: POST /api/v1/research {...}
    APP->>APP: routes through real code\nbut all stores are in-memory

    APP-->>TEST: 202 response
    TEST->>PYTEST: assert session_id present ✓

    PYTEST->>CONF: teardown fixtures
    CONF->>CONF: SQLite temp file deleted\nfakeredis cleared
```

### Fixture scope and lifecycle

```mermaid
gantt
    title Fixture Lifecycle During a Test Run
    dateFormat X
    axisFormat %s

    section Session scope (created once)
    settings_override   :0, 100
    memory_vector_store :0, 100
    memory_graph_store  :0, 100

    section Function scope (created per test)
    sqlite_db test_1     :0, 25
    fake_redis test_1    :0, 25
    test_client test_1   :0, 25

    sqlite_db test_2     :25, 50
    fake_redis test_2    :25, 50
    test_client test_2   :25, 50

    sqlite_db test_3     :50, 75
    fake_redis test_3    :50, 75
    test_client test_3   :50, 75
```

---

## Infrastructure at P1-4 · Full Phase 1 Picture (with Makefile + .env)

### End-to-end developer workflow

```mermaid
flowchart TD
    subgraph developer_machine ["Developer Machine"]
        CLONE["git clone\n(or git pull)"]
        ENV_EX[".env.example\nin repo"]
        ENV[".env\nlocal, not in git"]
        MK["Makefile"]
    end

    subgraph make_targets ["make commands"]
        SETUP["make setup\n1. create .venv\n2. pip install -r requirements.txt\n3. copy .env.example → .env"]
        BACKEND["make backend\nuvicorn backend.app.main:app\n--host 0.0.0.0 --port 8001 --reload"]
        TEST["make test\npytest tests/ -v\n(all offline fixtures active)"]
        DEMO["make demo\npython -m scripts.demo\n(runs canonical question)"]
        INGEST["make ingest\npython -m rag.ingest\n(indexes sample_data/documents/)"]
    end

    subgraph ports ["Network Ports (Phase 1)"]
        P8001["localhost:8001\nFastAPI backend"]
    end

    CLONE --> ENV_EX
    ENV_EX -->|"developer copies + edits"| ENV
    ENV -->|"read by python-dotenv"| SETUP

    MK --> SETUP
    MK --> BACKEND
    MK --> TEST
    MK --> DEMO
    MK --> INGEST

    BACKEND --> P8001
```

### Complete component wiring at end of Phase 1

```mermaid
graph TB
    subgraph entry ["Entry Points"]
        UV["uvicorn\nmake backend"]
        PT["pytest\nmake test"]
    end

    subgraph app ["FastAPI Application"]
        subgraph mw ["Middleware"]
            RCM["RequestContextMiddleware\nX-Request-ID"]
        end
        subgraph routers ["Routers"]
            HR["/health/live\n/health/ready"]
        end
        subgraph lifecycle ["Lifespan"]
            LIFE["startup: create tables\nshutdown: cleanup"]
        end
    end

    subgraph core ["backend/app/core/"]
        CFG["config.py\nSettings singleton"]
        LOG["logging.py\nStructuredLogger"]
    end

    subgraph test_doubles ["Test Infrastructure (pytest only)"]
        SQ["SQLite (temp)"]
        FRD["fakeredis"]
        MV["MemoryVectorStore"]
        MG["MemoryGraphStore"]
        FLLM["FakeLLM"]
        TC["httpx TestClient"]
    end

    subgraph future ["Future phases (not yet wired)"]
        SERVICES["services/"]
        AGENTS["agents/"]
        RAG["rag/"]
    end

    UV --> app
    PT --> test_doubles --> app

    app --> CFG
    app --> LOG
    RCM --> LOG
    HR --> CFG
    LIFE --> CFG

    app -.->|"Phase 2+"| SERVICES
    app -.->|"Phase 10+"| AGENTS
    app -.->|"Phase 6+"| RAG
```

---

## Networking Summary for Phase 1

| Component | Protocol | Port | Notes |
|-----------|----------|------|-------|
| FastAPI backend | HTTP | 8001 | Uvicorn, local only in Phase 1 |
| SQLite | File I/O | n/a | No network — file on disk or /tmp in tests |
| fakeredis | In-process | n/a | No network — Python object |
| MemoryVectorStore | In-process | n/a | No network — Python dict |
| MemoryGraphStore | In-process | n/a | No network — Python dict |
| FakeLLM | In-process | n/a | No network — scripted responses |

> **Phase 14** introduces Docker Compose and maps real services to their ports:
> PostgreSQL → 5432, Redis → 6379, Qdrant → 6333, Neo4j → 7687.
> Phase 1 intentionally uses zero network services other than the FastAPI port itself.

---

## Key Infra Principles Set in Phase 1

```mermaid
mindmap
  root((Phase 1 Infra Principles))
    Single config source
      All settings in config.py
      No hard-coded values in code
      .env for secrets
    Middleware-first observability
      X-Request-ID on every response
      Log enrichment from context
    Zero-dependency testing
      All services replaced in-process
      No Docker required for tests
    Graceful degradation
      Health endpoint reports degraded
      Not 500 when non-critical store down
    One-command dev workflow
      make setup → make demo → make test
```
