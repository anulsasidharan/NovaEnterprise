# Phase 4 — Project System Design Evolution

> This document traces how the system design grows across the three sub-tasks of Phase 4.
> Each diagram shows the state of the architecture **at the end of that sub-task**.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview of Phase 4 (Browse and Contract API)

Phase 4 adds the public-facing read API: a documented contract, browse routes for all entity types,
and the research session polling mechanism. No new storage or AI infrastructure is added — this phase
is about **exposing** what Phases 1–3 built.

| Sub-Task | What It Adds |
|----------|-------------|
| P4-1 | `docs/API_CONTRACT.md` and `docs/FRONTEND_ASSUMPTIONS.md` — written contract for all endpoints |
| P4-2 | `backend/app/api/browse.py` — customers, incidents, decisions, graph entities; `schemas/browse.py` |
| P4-3 | `backend/app/api/research.py` — POST research (202), GET status, GET events; `schemas/research.py` |

---

## System State Inherited from Phases 1–3

Before Phase 4 starts, the system has:

```mermaid
flowchart TD
    subgraph core ["Core (Phase 1)"]
        CFG["config.py"]
        LOG["logging.py"]
        HEALTH["health.py\n/health/live\n/health/ready"]
        REQCTX["RequestContextMiddleware\nX-Request-ID"]
    end

    subgraph security ["Security (Phase 3)"]
        SEC["security.py\nJWT · require_role()"]
        AUTH["auth.py\n/api/v1/auth/*"]
        RL["RateLimitMiddleware\nsliding window"]
        AUD["AuditMiddleware\nmutating requests"]
    end

    subgraph data ["Persistence (Phase 2)"]
        DB["SQLAlchemy models\nSQLite / PostgreSQL"]
        REPO["Repositories\nResearch · Document\nGraph · Audit"]
    end

    CFG --> SEC
    SEC --> AUTH
    REQCTX --> AUD
    AUD --> RL
```

Phase 4 adds the browse routes and research session API on top of this foundation.

---

## Design at P4-1 · API Contract Docs

### What is added

P4-1 adds no code — it adds two Markdown files that become the shared blueprint for all future work:

```mermaid
flowchart LR
    subgraph contract ["docs/ (Phase 4 P4-1)"]
        AC["API_CONTRACT.md\n- Every endpoint\n- Request/response shapes\n- Auth requirements\n- Error codes"]
        FA["FRONTEND_ASSUMPTIONS.md\n- Polling contract\n- Terminal state guarantees\n- Header guarantees\n- Role permission table"]
    end

    FE["Next.js Frontend\n(Phase 13)"]
    BE["FastAPI Backend\n(all phases)"]

    AC --> FE
    AC --> BE
    FA --> FE
```

### Design principle: API-first

```mermaid
sequenceDiagram
    participant PM as Product / Design
    participant FE as Frontend (Phase 13)
    participant BE as Backend (Phase 4+)

    PM->>BE: define requirements
    BE->>BE: write API_CONTRACT.md (P4-1)
    BE-->>FE: share contract doc
    Note over FE,BE: Both teams build in parallel against the contract
    FE->>FE: build pages against contract
    BE->>BE: implement browse routes (P4-2)
    BE->>BE: implement research status API (P4-3)
    FE->>BE: integrate — contract guarantees compatibility
```

---

## Design at P4-2 · Browse Routes

### New components

```mermaid
flowchart TD
    subgraph p42 ["Phase 4 P4-2 additions"]
        BSCH["schemas/browse.py\nCustomerOut\nIncidentOut\nDecisionOut\nGraphEntityOut\nGraphEntityDetail\nList wrappers"]
        BAPI["api/browse.py\nGET /api/v1/customers\nGET /api/v1/customers/{id}\nGET /api/v1/incidents\nGET /api/v1/incidents/{id}\nGET /api/v1/decisions\nGET /api/v1/decisions/{id}\nGET /api/v1/graph/entities\nGET /api/v1/graph/entities/{id}"]
    end

    subgraph auth ["Phase 3 security (unchanged)"]
        RR["require_role('viewer', ...)"]
    end

    subgraph data ["In-memory seed data\n(Phase 2 DB integration in P2-2)"]
        CUST["_CUSTOMERS list[CustomerOut]"]
        INC["_INCIDENTS list[IncidentOut]"]
        DEC["_DECISIONS list[DecisionOut]"]
        GEN["_GRAPH_ENTITIES list[GraphEntityOut]"]
        ADJ["_adjacency dict"]
    end

    BAPI -->|"enforces"| RR
    BAPI -->|"reads"| CUST
    BAPI -->|"reads"| INC
    BAPI -->|"reads"| DEC
    BAPI -->|"reads"| GEN
    BAPI -->|"builds neighbors from"| ADJ
    BAPI -->|"serialises via"| BSCH
```

### Browse request lifecycle

```mermaid
sequenceDiagram
    participant CLI as Client (browser)
    participant MW as Middleware stack
    participant RT as browse.py router
    participant SEC as security.py

    CLI->>MW: GET /api/v1/incidents?severity=P1
    MW->>MW: RequestContextMiddleware stamps X-Request-ID
    MW->>MW: RateLimitMiddleware checks quota
    MW->>RT: passes request
    RT->>SEC: require_role("viewer") check
    SEC-->>RT: TokenData (sub, role)
    RT->>RT: filter _INCIDENTS by severity=="P1"
    RT->>RT: apply skip / limit pagination
    RT-->>MW: IncidentListOut JSON
    MW->>MW: AuditMiddleware logs (GET — skipped)
    MW->>MW: RequestContextMiddleware copies X-Request-ID to response
    MW-->>CLI: 200 {"items": [...], "total": 4}
```

### Full layer stack at end of P4-2

```mermaid
flowchart TD
    CLIENT["Browser / API Client"]

    subgraph mw ["Middleware (Phase 3)"]
        RCM["RequestContextMiddleware\noutermost — X-Request-ID"]
        AUM["AuditMiddleware\nmutating requests only"]
        RLM["RateLimitMiddleware\n120 req/min sliding window"]
    end

    subgraph routes ["Routes"]
        HR["health.py\n/health/*"]
        AR["auth.py\n/api/v1/auth/*"]
        BR["browse.py ← NEW\n/api/v1/customers\n/api/v1/incidents\n/api/v1/decisions\n/api/v1/graph/entities"]
    end

    subgraph schemas ["Schemas (NEW)"]
        BS["browse.py\nCustomerOut · IncidentOut\nDecisionOut · GraphEntityOut"]
    end

    subgraph security ["Security (Phase 3)"]
        SEC["require_role()\nJWT verification"]
    end

    CLIENT --> RCM --> AUM --> RLM
    RLM --> HR
    RLM --> AR
    RLM --> BR
    BR --> SEC
    BR --> BS
```

---

## Design at P4-3 · Research Session Status API

### New components

```mermaid
flowchart TD
    subgraph p43 ["Phase 4 P4-3 additions"]
        RSCH["schemas/research.py\nResearchSessionCreate\nResearchSessionOut\nResearchSessionCreated\nWorkflowEventOut\nWorkflowEventsOut"]
        RAPI["api/research.py\nPOST /api/v1/research (202)\nGET  /api/v1/research\nGET  /api/v1/research/{id}\nGET  /api/v1/research/{id}/events"]
        STORE["_sessions dict (in-memory)\n_events dict (in-memory)\nPhase 11 replaces with DB service"]
        BG["BackgroundTask\n_simulate_workflow()\nPhase 11 replaces with LangGraph"]
    end

    RAPI -->|"analyst/admin for POST"| SEC["require_role()"]
    RAPI -->|"reads/writes"| STORE
    RAPI -->|"schedules"| BG
    BG -->|"updates"| STORE
    RAPI -->|"serialises via"| RSCH
```

### Research session 202 + polling lifecycle

```mermaid
sequenceDiagram
    participant ANL as Analyst (browser)
    participant API as FastAPI
    participant BGT as BackgroundTask
    participant STORE as _sessions dict

    ANL->>API: POST /api/v1/research {question}
    API->>API: validate (5..2000 chars)
    API->>STORE: create session {status: "pending"}
    API->>BGT: schedule _simulate_workflow(session_id)
    API-->>ANL: 202 {session_id, status: "pending"}

    Note over BGT,STORE: Background task runs asynchronously
    BGT->>STORE: update status → "running"
    BGT->>STORE: write workflow events
    BGT->>STORE: update status → "completed", answer set

    loop Poll every 2 seconds
        ANL->>API: GET /api/v1/research/{session_id}
        API->>STORE: lookup session
        STORE-->>API: session object
        API-->>ANL: 200 {status: "running" or "completed"}
    end

    ANL->>API: GET /api/v1/research/{session_id}/events
    API->>STORE: lookup events
    API-->>ANL: 200 {events: [...], total: 11}
```

### Status state machine

```mermaid
stateDiagram-v2
    [*] --> pending : POST /api/v1/research
    pending --> running : workflow starts
    running --> completed : workflow succeeds
    running --> failed : unrecoverable error
    completed --> [*] : terminal state — stop polling
    failed --> [*] : terminal state — stop polling
```

### Complete system layer view at end of Phase 4

```mermaid
flowchart TD
    CLIENT["Browser / API Client"]

    subgraph middleware ["Middleware Stack"]
        RCM["RequestContextMiddleware"]
        AUM["AuditMiddleware"]
        RLM["RateLimitMiddleware"]
    end

    subgraph routes ["API Routes"]
        HR["health.py"]
        AR["auth.py"]
        BR["browse.py\ncustomers · incidents\ndecisions · graph"]
        RR["research.py ← NEW\nPOST research (202)\nGET status · events"]
    end

    subgraph schemas ["Pydantic Schemas"]
        BS["browse.py"]
        RS["research.py ← NEW"]
    end

    subgraph security ["Security"]
        SEC["require_role()"]
        JWT["JWT verification"]
    end

    subgraph session_store ["In-memory Session Store (Phase 4)"]
        SS["_sessions dict"]
        SE["_events dict"]
    end

    subgraph phase11_placeholder ["Phase 11 — replaces session store"]
        P11["ResearchService\n+ LangGraph workflow\n+ DB persistence"]
    end

    CLIENT --> RCM --> AUM --> RLM
    RLM --> HR & AR & BR & RR
    BR & RR --> SEC --> JWT
    BR --> BS
    RR --> RS
    RR --> SS & SE
    P11 -.->|"replaces"| SS & SE

    style phase11_placeholder fill:#f9f,stroke:#999,stroke-dasharray:5 5
```

---

## Key Design Decisions in Phase 4

### Decision 1: In-memory data for Phase 4, DB-backed in Phase 2

The browse routes serve data from in-memory lists. This is deliberate:
- Phase 4 establishes the **HTTP contract** — the shape of responses, the RBAC rules, the pagination pattern.
- The actual data layer (Phase 2 repositories and seed database) will back these same routes without any
  change to the HTTP shape.
- Tests pass in Phase 4 regardless of whether a database is running.

This is the **adapter pattern** applied to data: the route does not care whether data comes from memory
or PostgreSQL — it always returns the same response shape.

### Decision 2: 202 Accepted over 200 OK for research

Returning 202 (not 200) for `POST /api/v1/research` enforces the polling contract from day one.
If the route returned 200 and a synchronous answer, the frontend might skip polling. With 202, the
frontend *must* implement the polling loop, which will continue to work when Phase 11 replaces the
stub with the real AI workflow that takes ~7 seconds.

### Decision 3: Events endpoint for transparency

The workflow events endpoint (`GET /api/v1/research/{id}/events`) is not strictly needed for the
answer — it is for **trust and auditability**. An analyst can verify that the system actually ran
graph traversals and SQL queries, not just made up an answer. This aligns with the product requirement
that every retrieval step is "open to inspection."

---

## Evolution Summary

```mermaid
flowchart LR
    P1["Phase 1\nRuntime skeleton\nConfig · Health · Logging"]
    P2["Phase 2\nPersistence\nModels · Seed data"]
    P3["Phase 3\nSecurity\nJWT · RBAC · Rate limit"]
    P4["Phase 4 ← HERE\nAPI Contract\nBrowse routes\nResearch status API"]
    P5["Phase 5+\nAI · RAG · Workflow\nLangGraph · Frontend"]

    P1 --> P2 --> P3 --> P4 --> P5
```

At the end of Phase 4, the system has:
- A fully documented API contract.
- 8 browse routes across 4 entity types, all RBAC-enforced.
- A 202-and-poll research session API with a status lifecycle and event stream.
- 75 passing tests covering all functional requirements.
- Zero external dependencies: everything runs offline with the fake provider, in-memory stores, and
  fakeredis.
