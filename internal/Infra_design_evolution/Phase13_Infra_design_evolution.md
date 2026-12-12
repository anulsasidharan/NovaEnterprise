# Phase 13 — Infrastructure Design Evolution

> This document explains the infrastructure wiring, component routing, and
> network topology introduced in Phase 13 (Frontend Research Console).
> Phase 13 adds a second process (Next.js :3001) alongside the existing FastAPI
> backend (:8001), connected by a rewrite proxy.

---

## Infrastructure Baseline (Phases 1–12)

Before Phase 13, only one process exists: the FastAPI backend.
Clients must use developer tools (curl, Postman) to interact with it.

```mermaid
graph LR
    subgraph Machine["Developer Machine"]
        subgraph Backend["Process: uvicorn :8001"]
            FA["FastAPI app\nmain.py"]
            MW["Middleware stack\n(request-id, audit, rate-limit)"]
            ROUTES_B["Routers\nauth / research / browse / documents"]
            LG_B["LangGraph Workflow"]
            STORES_B[("SQLite · Redis\nVector · Graph")]
        end
    end

    DEV["Developer\ncurl / Postman"] -->|HTTP :8001| FA

    note["Phase 13 adds a second process on :3001\nthat browser users interact with instead"]
    style note fill:#fff9c4
```

---

## P13-1: Next.js App Shell — New Process on :3001

A second process (Next.js dev server) starts on port 3001.
The critical addition: a **rewrite proxy** that forwards `/api/*` to `:8001`.

```mermaid
graph TD
    subgraph Machine["Developer Machine"]
        subgraph FE["Process: next dev :3001"]
            NEXT["Next.js 15\nApp Router"]
            LAYOUT_N["layout.tsx\nNavbar + global styles"]
            HOME_N["/ page.tsx\nWelcome screen"]
            PROXY_N["Rewrite Proxy\nnext.config.ts\n/api/* → :8001/api/*"]
        end

        subgraph BE["Process: uvicorn :8001"]
            FA2["FastAPI"]
        end
    end

    BROWSER["Browser\nhttp://localhost:3001"] -->|GET /| NEXT
    NEXT --> LAYOUT_N
    NEXT --> HOME_N

    BROWSER -->|GET /api/v1/health| PROXY_N
    PROXY_N -->|forwards to| FA2

    style FE fill:#e3f2fd
    style PROXY_N fill:#fff3e0
```

**Rewrite rule (next.config.ts):**
```
source:      /api/:path*
destination: http://localhost:8001/api/:path*
```
The browser only ever sees port 3001. The proxy is entirely server-side (runs inside the Next.js node process).

---

## P13-2: API Client Wiring

`src/lib/api.ts` is the single point of contact between React components and the backend.
Every function constructs an `Authorization: Bearer <token>` header.

```mermaid
graph LR
    subgraph Browser["Browser Process (JS runtime)"]
        COMP["React Component\n(any page)"]
        APICLIENT["src/lib/api.ts\nfunctions: getDemoToken\ncreateResearchSession\ngetResearchSession\ngetSessionEvents\nlistDocuments\ngetCustomers / getIncidents"]
    end

    subgraph NextNode["Next.js Node Process (:3001)"]
        REWRITE["Rewrite Proxy"]
    end

    subgraph FastAPI["FastAPI Process (:8001)"]
        MIDDLEWARE["RequestContextMiddleware\nAuditMiddleware\nRateLimitMiddleware"]
        ROUTER["Route Handlers\nreq → response JSON"]
    end

    COMP -->|"calls function"| APICLIENT
    APICLIENT -->|"fetch('/api/v1/...')\nAuthorization: Bearer JWT"| REWRITE
    REWRITE -->|"http://localhost:8001/api/v1/..."| MIDDLEWARE
    MIDDLEWARE --> ROUTER
    ROUTER -->|"JSON response"| MIDDLEWARE
    MIDDLEWARE -->|"response"| REWRITE
    REWRITE -->|"response"| APICLIENT
    APICLIENT -->|"typed data"| COMP

    style APICLIENT fill:#e8f5e9
```

**Header propagation:**
1. Browser sends request with `Authorization: Bearer <JWT>`
2. Proxy forwards the header unchanged
3. FastAPI's `require_role` middleware validates the JWT
4. `X-Request-ID` is added by `RequestContextMiddleware` and returned in the response

---

## P13-3: Auth Flow — Token Acquisition and Storage

The JWT lifecycle from login through every subsequent request.

```mermaid
sequenceDiagram
    participant Browser
    participant NextProxy as Next.js Proxy (:3001)
    participant FastAPI as FastAPI (:8001)
    participant LocalStorage

    Browser->>NextProxy: GET /api/v1/auth/demo-token/analyst
    NextProxy->>FastAPI: GET /api/v1/auth/demo-token/analyst
    FastAPI-->>NextProxy: { access_token: "eyJ...", role: "analyst" }
    NextProxy-->>Browser: { access_token: "eyJ...", role: "analyst" }
    Browser->>LocalStorage: setItem("nova_token", "eyJ...")
    Browser->>LocalStorage: setItem("nova_role", "analyst")

    Note over Browser,LocalStorage: Token stored — used for all future calls

    Browser->>NextProxy: POST /api/v1/research\nAuthorization: Bearer eyJ...
    NextProxy->>FastAPI: POST /api/v1/research\nAuthorization: Bearer eyJ...
    FastAPI-->>Browser: 202 { session_id: "abc-123" }
```

**localStorage layout:**
```
nova_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
nova_role  = "analyst"
```

Both are read by `src/lib/auth.ts:getToken()` and `getRole()` and used to control which UI elements render.

---

## P13-4: Polling Architecture — Research Status Updates

The browser polls the backend every 2 seconds until the research session is complete.

```mermaid
sequenceDiagram
    participant Browser
    participant NextProxy as Next.js Proxy (:3001)
    participant FastAPI as FastAPI (:8001)
    participant LangGraph

    Browser->>NextProxy: POST /api/v1/research { question }
    NextProxy->>FastAPI: POST /api/v1/research { question }
    FastAPI->>LangGraph: BackgroundTask.add_task(run_workflow)
    FastAPI-->>Browser: 202 { session_id: "abc-123", status: "pending" }

    Note over Browser: navigate to /research/abc-123
    Note over Browser: setInterval(poll, 2000)

    loop Every 2 seconds while status == pending|running
        Browser->>NextProxy: GET /api/v1/research/abc-123
        NextProxy->>FastAPI: GET /api/v1/research/abc-123
        FastAPI-->>Browser: { status: "running", ... }
        Browser->>Browser: update UI (animate)
    end

    Note over LangGraph: 13 nodes complete
    FastAPI->>FastAPI: status = "completed", answer = "..."

    Browser->>NextProxy: GET /api/v1/research/abc-123
    NextProxy->>FastAPI: GET /api/v1/research/abc-123
    FastAPI-->>Browser: { status: "completed", answer: "..." }
    Browser->>Browser: clearInterval — display answer
    Browser->>NextProxy: GET /api/v1/research/abc-123/events
    NextProxy->>FastAPI: GET /api/v1/research/abc-123/events
    FastAPI-->>Browser: { events: [...11 workflow steps...] }
```

**Network cost of polling:** Each poll is a lightweight GET request (< 1 KB). At 2-second intervals over a 10-second research session, this is 5 requests — negligible.

---

## P13-5: Full Infrastructure Topology

Complete picture after all Phase 13 sub-tasks.

```mermaid
graph TD
    subgraph ClientBrowser["Client Browser"]
        USER["User\n(analyst / viewer / admin)"]
        JS["React JS Runtime\nstate management + DOM"]
        LS2["localStorage\nnova_token / nova_role"]
    end

    subgraph FEProcess["Next.js Process (:3001)"]
        APP["App Router\nlayout.tsx → pages"]
        PAGES2["Pages\n/ login search research/[id]\nknowledge-graph documents"]
        LIB["src/lib/\napi.ts + auth.ts"]
        RW["Rewrite Proxy\n/api/* → :8001"]
    end

    subgraph BEProcess["FastAPI Process (:8001)"]
        MW2["Middleware Stack\nRequestContext + Audit + RateLimit"]
        ROUTERS2["Routers\nauth · research · browse · documents"]
        SVC["Services\nResearchService + ApprovalService"]
        GRAPH2["LangGraph Workflow\n13 nodes"]
        subgraph Stores2["Stores"]
            DB2[("SQLite")]
            VEC2["Vector Store"]
            GR2["Graph Store"]
            RD2["Redis"]
        end
    end

    USER -->|"clicks"| JS
    JS --> PAGES2
    PAGES2 --> LIB
    LIB -->|"reads/writes"| LS2
    LIB -->|"fetch /api/v1/..."| RW
    RW -->|"forwards"| MW2
    MW2 --> ROUTERS2
    ROUTERS2 --> SVC
    SVC --> GRAPH2
    GRAPH2 --> DB2
    GRAPH2 --> VEC2
    GRAPH2 --> GR2
    GRAPH2 --> RD2

    style ClientBrowser fill:#e3f2fd
    style FEProcess fill:#e8f5e9
    style BEProcess fill:#fff3e0
```

---

## Port and Process Summary

| Process | Port | Technology | Starts with |
|---------|------|------------|-------------|
| Frontend | 3001 | Next.js 15 | `npm run dev` (from `frontend/`) |
| Backend | 8001 | FastAPI + uvicorn | `make backend` |
| (Dev only) | — | fakeredis (in-process) | automatic with `USE_FAKE_REDIS=true` |
| (Dev only) | — | SQLite (file-based) | automatic with empty `DATABASE_URL` |

---

## Request Lifecycle (Complete Path)

```
User clicks "Start Research"
  │
  ▼ React onClick → handleSubmit()
  │
  ▼ api.ts:createResearchSession(token, question)
  │
  ▼ fetch("POST /api/v1/research", { body: { question }, headers: { Authorization } })
  │
  ▼ Next.js rewrite: /api/* → localhost:8001/api/*
  │
  ▼ RequestContextMiddleware: assigns X-Request-ID
  │
  ▼ AuditMiddleware: records mutating POST request
  │
  ▼ RateLimitMiddleware: checks token bucket (Redis)
  │
  ▼ research router: creates session row in SQLite, adds BackgroundTask
  │
  ▼ Returns 202 immediately { session_id, status: "pending" }
  │
  ▼ Browser navigates to /research/{session_id}
  │
  ▼ setInterval starts — polls GET /research/{session_id} every 2s
  │
(Background: LangGraph runs 13 workflow nodes, writes results to SQLite)
  │
  ▼ Poll returns status = "completed"
  │
  ▼ clearInterval, display answer + workflow events
```
