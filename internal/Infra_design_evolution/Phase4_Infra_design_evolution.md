# Phase 4 — Infrastructure and Component Wiring Design Evolution

> This document explains the infrastructure wiring, component routing, and networking introduced
> or changed during Phase 4. It traces how each sub-task changes the running system.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview

Phase 4 adds no new infrastructure components. No new database, no new cache, no new container.
What it adds is **more routes inside the FastAPI application** and **two documentation files**.

The infrastructure picture is the same as Phase 3. The changes in Phase 4 are entirely at the
**application routing layer**: which URL paths the FastAPI server handles and what it returns.

This is an important architectural principle: **infrastructure and logic are decoupled**. Adding new
API endpoints does not require provisioning new infrastructure — the same process, the same port, the
same network just handles more paths.

---

## Infrastructure State at the Start of Phase 4

The same as Phase 3: a single FastAPI process listening on port 8001.

```mermaid
flowchart TD
    subgraph host ["Developer machine (or container)"]
        subgraph backend ["FastAPI process — port 8001"]
            MAIN["main.py\napp factory"]
            subgraph mw ["Middleware stack"]
                RCM["RequestContextMiddleware\n(outermost)"]
                AUM["AuditMiddleware"]
                RLM["RateLimitMiddleware\n(innermost)"]
            end
            subgraph routes_p3 ["Routes (Phase 3)"]
                HR["/health/*"]
                AR["/api/v1/auth/*"]
            end
        end
        subgraph stores ["Backing stores (Phase 3)"]
            DB["SQLite\ndata/enterprise.db"]
            FAKEREDIS["fakeredis\nin-process"]
        end
    end

    BROWSER["Browser / curl"] -->|"HTTP :8001"| backend
    RLM -->|"reads/writes rate counters"| FAKEREDIS
    AUM -->|"logs to"| DB
```

---

## P4-1 · API Contract Docs — Infrastructure Impact

No infrastructure change. Two Markdown files are added to the `docs/` folder on disk.

```mermaid
flowchart LR
    subgraph disk ["File system"]
        AC["docs/API_CONTRACT.md"]
        FA["docs/FRONTEND_ASSUMPTIONS.md"]
    end

    FE_DEV["Frontend developer\n(reads contract)"]
    BE_DEV["Backend developer\n(implements contract)"]

    disk -->|"read by"| FE_DEV
    disk -->|"read by"| BE_DEV
```

The infrastructure wiring is unchanged. These files are developer artifacts, not runtime components.

---

## P4-2 · Browse Routes — Application Routing Changes

### New route registrations in `main.py`

```python
app.include_router(browse_router)   # adds 8 new paths under /api/v1/
```

The middleware stack is **unchanged**. The same three middleware layers process every request on every
path, old and new.

```mermaid
flowchart TD
    subgraph backend ["FastAPI process — port 8001 (unchanged)"]
        subgraph mw ["Middleware (unchanged from Phase 3)"]
            RCM["RequestContextMiddleware"]
            AUM["AuditMiddleware"]
            RLM["RateLimitMiddleware"]
        end
        subgraph routes ["Routes"]
            HR["/health/*"]
            AR["/api/v1/auth/*"]
            BR["/api/v1/customers\n/api/v1/incidents\n/api/v1/decisions\n/api/v1/graph/entities\n← NEW in P4-2"]
        end
        subgraph mem ["In-process memory (Phase 4 stub)"]
            M1["_CUSTOMERS list"]
            M2["_INCIDENTS list"]
            M3["_DECISIONS list"]
            M4["_GRAPH_ENTITIES list"]
        end
    end

    BROWSER["Browser"] -->|":8001"| RCM --> AUM --> RLM
    RLM --> HR & AR & BR
    BR -->|"reads"| M1 & M2 & M3 & M4
```

### Request routing for a browse call

```mermaid
sequenceDiagram
    participant CLI as Client
    participant :8001 as FastAPI :8001
    participant MW as Middleware stack
    participant RT as browse.py router
    participant MEM as In-memory data

    CLI->>:8001: GET /api/v1/incidents?severity=P1 (Bearer token)
    :8001->>MW: RequestContextMiddleware stamps X-Request-ID
    MW->>MW: AuditMiddleware — GET, skip audit
    MW->>MW: RateLimitMiddleware — count request in fakeredis
    MW->>RT: route matched → list_incidents()
    RT->>RT: require_role("viewer") — verify JWT
    RT->>MEM: filter _INCIDENTS by severity=="P1"
    MEM-->>RT: 4 matching incidents
    RT-->>MW: IncidentListOut JSON
    MW->>MW: RequestContextMiddleware copies X-Request-ID to response
    MW-->>CLI: 200 OK  X-Request-ID: uuid  X-RateLimit-Remaining: 119
```

### Port-level routing table after P4-2

| Method | Path | Min role | Handled by |
|--------|------|----------|-----------|
| GET | `/health/live` | none | health.py |
| GET | `/health/ready` | none | health.py |
| POST | `/api/v1/auth/token` | none | auth.py |
| GET | `/api/v1/auth/demo-token/{role}` | none | auth.py |
| GET | `/api/v1/auth/me` | any | auth.py |
| GET | `/api/v1/customers` | viewer | browse.py ← NEW |
| GET | `/api/v1/customers/{id}` | viewer | browse.py ← NEW |
| GET | `/api/v1/incidents` | viewer | browse.py ← NEW |
| GET | `/api/v1/incidents/{id}` | viewer | browse.py ← NEW |
| GET | `/api/v1/decisions` | viewer | browse.py ← NEW |
| GET | `/api/v1/decisions/{id}` | viewer | browse.py ← NEW |
| GET | `/api/v1/graph/entities` | viewer | browse.py ← NEW |
| GET | `/api/v1/graph/entities/{id}` | viewer | browse.py ← NEW |

---

## P4-3 · Research Session API — Application Routing Changes

### New route registrations in `main.py`

```python
app.include_router(research_router)  # adds 4 new paths under /api/v1/research
```

### New in-process storage and async wiring

Phase 4 introduces a **BackgroundTask** — a FastAPI mechanism that lets a function run *after* the HTTP
response is sent. The task runs inside the same process, in the same event loop, without a separate
worker or message queue.

```mermaid
flowchart TD
    subgraph backend ["FastAPI process — port 8001"]
        subgraph mw ["Middleware (unchanged)"]
            RCM2["RequestContextMiddleware"]
            AUM2["AuditMiddleware"]
            RLM2["RateLimitMiddleware"]
        end
        subgraph routes2 ["Routes"]
            HR2["/health/*"]
            AR2["/api/v1/auth/*"]
            BR2["/api/v1/customers etc."]
            RES["/api/v1/research/*\n← NEW in P4-3"]
        end
        subgraph mem2 ["In-process memory (Phase 4)"]
            SS["_sessions dict\nsession_id → ResearchSessionOut"]
            SE["_events dict\nsession_id → list[WorkflowEventOut]"]
        end
        subgraph bg ["Event loop"]
            BGT["BackgroundTask\n_simulate_workflow()\nruns after 202 is sent"]
        end
    end

    BROWSER2["Browser"] -->|":8001"| RCM2 --> AUM2 --> RLM2
    RLM2 --> HR2 & AR2 & BR2 & RES
    RES -->|"writes"| SS & SE
    RES -->|"schedules"| BGT
    BGT -->|"updates"| SS & SE
```

### Post + poll wiring

```mermaid
sequenceDiagram
    participant CLI as Analyst browser
    participant :8001 as FastAPI :8001
    participant BGT as BackgroundTask (in-process)
    participant SS as _sessions dict
    participant SE as _events dict

    CLI->>:8001: POST /api/v1/research {question}
    :8001->>SS: write session {status: "pending"}
    :8001->>SE: write empty events list
    :8001->>BGT: schedule _simulate_workflow()
    :8001-->>CLI: 202 Accepted {session_id: "uuid-..."}
    Note over :8001,BGT: 202 is sent; then background task runs
    BGT->>SS: update status → "running"
    BGT->>SE: write 11 workflow events
    BGT->>SS: update status → "completed", answer set

    loop Every 2s until terminal
        CLI->>:8001: GET /api/v1/research/uuid-...
        :8001->>SS: read session
        SS-->>:8001: session object
        :8001-->>CLI: 200 {status: "running"/"completed"}
    end

    CLI->>:8001: GET /api/v1/research/uuid-.../events
    :8001->>SE: read events
    SE-->>:8001: 11 events
    :8001-->>CLI: 200 {events: [...]}
```

### Why in-process background tasks (Phase 4), not a worker queue (Phase 11)?

| Phase 4 | Phase 11 (future) |
|---------|-----------|
| `FastAPI BackgroundTask` | Celery worker / Cloud Tasks / SQS |
| Runs in the web process | Runs in a separate worker process |
| No separate infrastructure | Requires a message broker (Redis/SQS) |
| Cannot resume if the server restarts | Durable, survives restarts |
| Enough for establishing the API contract | Required for production reliability |

Phase 4 uses the simpler approach because the goal is to prove the HTTP contract, not to build a
production-grade workflow. Phase 11 replaces `_simulate_workflow()` with the real LangGraph graph,
wrapped in a BackgroundTask that persists state to the database — but the HTTP contract (202 response,
polling URL, status lifecycle, events endpoint) remains identical.

---

## Full Infrastructure Diagram at End of Phase 4

```mermaid
flowchart TD
    subgraph local ["Developer machine"]
        subgraph backend ["FastAPI process — uvicorn — port 8001"]
            MAIN["main.py — app factory"]

            subgraph mw ["Middleware (outermost → innermost on inbound)"]
                RCM["1. RequestContextMiddleware\nstamps X-Request-ID UUID"]
                AUM["2. AuditMiddleware\nlogs POST/PUT/PATCH/DELETE"]
                RLM["3. RateLimitMiddleware\n120 req/min sliding window"]
            end

            subgraph routers ["Routers (registered in main.py)"]
                HR["health.py\n/health/live · /health/ready"]
                AR["auth.py\n/api/v1/auth/*\nPOST token · GET demo-token · GET me"]
                BR["browse.py  ← Phase 4 P4-2\nGET /api/v1/customers\nGET /api/v1/incidents\nGET /api/v1/decisions\nGET /api/v1/graph/entities"]
                RR["research.py  ← Phase 4 P4-3\nPOST /api/v1/research\nGET  /api/v1/research\nGET  /api/v1/research/{id}\nGET  /api/v1/research/{id}/events"]
            end

            subgraph inmem ["In-process memory (Phase 4 stubs)"]
                CUST["_CUSTOMERS list[CustomerOut]"]
                INC["_INCIDENTS list[IncidentOut]"]
                DEC["_DECISIONS list[DecisionOut]"]
                GEN["_GRAPH_ENTITIES list[GraphEntityOut]"]
                SS["_sessions dict"]
                SE["_events dict"]
                BGT["BackgroundTask pool\n_simulate_workflow()"]
            end
        end

        subgraph backing ["Backing stores (Phase 2–3)"]
            SQLITE["SQLite\ndata/enterprise.db\nAudit log · future research sessions"]
            FAKEREDIS["fakeredis\nrate-limit counters"]
        end

        subgraph docs ["Documentation (Phase 4 P4-1)"]
            AC["docs/API_CONTRACT.md"]
            FA["docs/FRONTEND_ASSUMPTIONS.md"]
        end
    end

    BROWSER["Browser / curl / test client"] -->|"HTTP :8001"| RCM
    RCM --> AUM --> RLM
    RLM --> HR & AR & BR & RR
    BR --> CUST & INC & DEC & GEN
    RR --> SS & SE
    RR --> BGT --> SS & SE
    AUM --> SQLITE
    RLM --> FAKEREDIS
```

---

## Infrastructure Changes That Come in Later Phases

| Phase | Infrastructure change | Why |
|-------|-----------------------|-----|
| Phase 11 | SQLite rows replace `_sessions` / `_events` dicts | Persistence across restarts; enables the DB-is-the-progress-bar pattern |
| Phase 11 | LangGraph workflow replaces `_simulate_workflow()` | Real 13-node AI pipeline |
| Phase 13 | Next.js :3001 added | Frontend application |
| Phase 14 | Docker Compose adds Qdrant, Neo4j, Redis containers | Production-grade stores |
| Phase 14 | Nginx or Traefik added | TLS termination and routing |

Phase 4 deliberately avoids all of these. The infrastructure stays minimal so the **API contract can be
tested and validated** before any heavy infrastructure is introduced.

---

## Network Topology Summary (Phase 4)

```mermaid
flowchart LR
    subgraph internet ["Analyst workstation"]
        CLI["Browser / curl\nlocalhost:3001 (Phase 13)\nor direct :8001"]
    end

    subgraph server ["Server (dev machine or container)"]
        FE["Next.js :3001\n(Phase 13 — not yet built)"]
        BE["FastAPI :8001"]
        SQLITE2["SQLite file"]
        FR2["fakeredis\nin-process"]
    end

    CLI -->|"REST API calls"| BE
    CLI -.->|"future (Phase 13)"| FE
    FE -.->|"future REST calls"| BE
    BE --> SQLITE2
    BE --> FR2

    style FE fill:#eee,stroke:#bbb,stroke-dasharray:5 5
```

At the end of Phase 4, only port **8001** is in use. Port 3001 (Next.js) is a placeholder for
Phase 13. All routes, all authentication, and all browse/research APIs are served from a single
FastAPI process — no load balancer, no service mesh, no message queue.

This simplicity is intentional for development. Phase 14 adds Docker Compose to bring the production
infrastructure topology closer to the development experience.
