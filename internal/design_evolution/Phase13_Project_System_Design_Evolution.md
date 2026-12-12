# Phase 13 — Project System Design Evolution

> This document traces how the system design grows across the five sub-tasks of Phase 13.
> Each diagram shows the state of the architecture **at the end of that sub-task group**.

---

## Overview of Phase 13 (Frontend Research Console)

Phase 13 adds the user-facing layer to a fully working backend.
Before this phase, only developers with API tools could interact with the system.

| Sub-Task | Deliverable | Key Capability Unlocked |
|----------|-------------|------------------------|
| P13-1 | App shell, layout, Tailwind, proxy config | Browser-accessible UI skeleton |
| P13-2 | Typed API client (`src/lib/api.ts`) | Type-safe HTTP calls from the browser |
| P13-3 | Login page + auth helpers | Role-based access from the browser |
| P13-4 | Search page + research detail (polling) | End-to-end research UX |
| P13-5 | Knowledge graph + documents pages | Full feature coverage |

---

## System State Inherited from Phase 12

Before Phase 13, the platform is a headless backend with no browser interface.

```mermaid
flowchart LR
    subgraph Backend["Backend (Phases 1-12)"]
        API["FastAPI :8001\n/api/v1/*"]
        LG["LangGraph Workflow\n13 nodes"]
        DB[("SQLite / Postgres")]
        VS["Vector Store"]
        GS["Graph Store"]
        REDIS["Redis / fakeredis"]
    end

    DEV["Developer\n(curl / Postman only)"] -->|HTTP| API
    API --> LG
    LG --> DB
    LG --> VS
    LG --> GS
    LG --> REDIS

    note["Gap: no browser UI — only developers can interact"]
    style note fill:#fff9c4
```

---

## P13-1: App Shell and Navigation Layout

Next.js 15 is initialised. A rewrite proxy forwards `/api/*` to `localhost:8001`.
Every page shares the same outer shell (navbar + main content area).

```mermaid
flowchart TD
    subgraph Browser["Browser (:3001)"]
        subgraph NextJS["Next.js 15 App"]
            LAYOUT["RootLayout (layout.tsx)\n- Navbar: Search | Knowledge Graph | Documents\n- Tailwind CSS global styles"]
            HOME["/ (page.tsx)\n- Welcome screen\n- Link to /search"]
        end
        PROXY["Next.js Rewrite Proxy\n/api/* → localhost:8001/api/*"]
    end

    subgraph Backend["FastAPI (:8001)"]
        API2["All existing /api/v1/* routes"]
    end

    Browser --> PROXY
    PROXY -->|forwards| API2

    style NextJS fill:#e8f5e9
    style PROXY fill:#fff3e0
```

**Key config — `next.config.ts`:**
```
/api/:path* → http://localhost:8001/api/:path*
```
This is invisible to the user. The browser thinks it's talking to :3001; the proxy silently routes to :8001.

---

## P13-2: Typed API Client

`src/lib/api.ts` is added. All HTTP calls go through this single file.

```mermaid
flowchart LR
    subgraph Pages["Pages (browser components)"]
        SP["search/page.tsx"]
        RP["research/[id]/page.tsx"]
        DP["documents/page.tsx"]
        KP["knowledge-graph/page.tsx"]
    end

    subgraph Client["src/lib/api.ts (NEW P13-2)"]
        FN1["getDemoToken(role)"]
        FN2["createResearchSession(token, q)"]
        FN3["getResearchSession(token, id)"]
        FN4["getSessionEvents(token, id)"]
        FN5["listDocuments(token)"]
        FN6["getCustomers / getIncidents"]
    end

    PROXY["Next.js Proxy\n/api/* → :8001"]
    API3["FastAPI :8001"]

    SP --> FN2
    RP --> FN3
    RP --> FN4
    DP --> FN5
    KP --> FN6

    FN1 --> PROXY
    FN2 --> PROXY
    FN3 --> PROXY
    FN4 --> PROXY
    FN5 --> PROXY
    FN6 --> PROXY
    PROXY --> API3

    style Client fill:#e8f5e9
```

**TypeScript interfaces defined:**
- `ResearchSession`, `WorkflowEvent`, `Customer`, `Incident`, `Document`, `GraphEntity`, `TokenResponse`

Each interface mirrors the Pydantic response schema on the backend exactly — breaking changes on either side fail the TypeScript compiler immediately.

---

## P13-3: Login Page and Role-Aware Layout

A login page and auth helper (`src/lib/auth.ts`) are added. The JWT lives in localStorage.

```mermaid
flowchart TD
    subgraph AuthFlow["Authentication Flow (NEW P13-3)"]
        LOGIN["login/page.tsx\n'Login as analyst/viewer/admin'"]
        AUTH["src/lib/auth.ts\ngetToken() / getRole() / logout()"]
        LS["localStorage\nnova_token\nnova_role"]
    end

    subgraph RoleUI["Role-Aware UI Logic"]
        ANALYST_UI["analyst / admin\n→ shows Upload button\n→ shows Request Delete button"]
        VIEWER_UI["viewer\n→ no upload\n→ no delete"]
    end

    LOGIN -->|"POST /api/v1/auth/demo-token/:role"| API4["FastAPI :8001"]
    API4 -->|"{ access_token }"| LOGIN
    LOGIN -->|stores| LS
    AUTH -->|reads| LS
    AUTH --> ANALYST_UI
    AUTH --> VIEWER_UI

    style AuthFlow fill:#e8f5e9
    style RoleUI fill:#fff3e0
```

**JWT flow in one sentence:** The browser gets a signed badge from the backend, stores it locally, and attaches it as `Authorization: Bearer <token>` to every future request.

---

## P13-4: Search Page and Research Session Detail (with Polling)

The core research UX is added. The polling loop drives real-time progress updates.

```mermaid
flowchart TD
    subgraph SearchFlow["Search + Polling Flow (NEW P13-4)"]
        SPAGE["search/page.tsx\n- textarea + Submit button\n- lists recent sessions"]
        RPAGE["research/[id]/page.tsx\n- status cards\n- answer display\n- workflow events"]
    end

    subgraph PollingLoop["Polling Loop (setInterval 2s)"]
        P1["GET /research/:id\nevery 2 seconds"]
        P2{"status ==\npending|running?"}
        P3["Update UI\n(animate 'in progress')"]
        P4["Stop polling\nDisplay answer + events"]
    end

    SPAGE -->|"POST /research { question }"| BACKEND["FastAPI :8001"]
    BACKEND -->|"202 { session_id }"| SPAGE
    SPAGE -->|"navigate"| RPAGE
    RPAGE --> P1
    P1 --> P2
    P2 -->|yes| P3
    P3 --> P1
    P2 -->|no| P4

    style SearchFlow fill:#e8f5e9
    style PollingLoop fill:#e3f2fd
```

**The 202 contract:** The backend never makes the browser wait. It says "I'll start working, check back in 2 seconds" (HTTP 202 Accepted). The browser's polling loop is the mechanism that bridges the async gap.

---

## P13-5: Complete Frontend — Knowledge Graph and Documents Pages

The final two pages complete the UI surface area.

```mermaid
flowchart LR
    subgraph Pages5["All Pages (Complete P13-5)"]
        P_HOME["/ — Welcome"]
        P_LOGIN["login — Role select"]
        P_SEARCH["search — Question input + history"]
        P_DETAIL["research/[id] — Live polling + answer"]
        P_KG["knowledge-graph — Customers + Incidents"]
        P_DOCS["documents — Upload + table + delete request"]
    end

    subgraph Lib["src/lib/"]
        API_LIB["api.ts — all HTTP calls"]
        AUTH_LIB["auth.ts — token helpers"]
    end

    subgraph Proxy["Next.js Proxy"]
        PROXY2["/api/* → :8001"]
    end

    subgraph FastAPI["FastAPI :8001"]
        R1["/api/v1/auth"]
        R2["/api/v1/research"]
        R3["/api/v1/browse"]
        R4["/api/v1/documents"]
    end

    P_LOGIN --> API_LIB --> PROXY2 --> R1
    P_SEARCH --> API_LIB --> PROXY2 --> R2
    P_KG --> API_LIB --> PROXY2 --> R3
    P_DOCS --> API_LIB --> PROXY2 --> R4

    P_HOME --> AUTH_LIB
    P_SEARCH --> AUTH_LIB
    P_DOCS --> AUTH_LIB

    style Pages5 fill:#e8f5e9
```

---

## Final Architecture: Two-Tier System

```mermaid
flowchart TD
    subgraph Tier1["Tier 1 — Frontend (Next.js :3001)"]
        SHELL["App Shell\nlayout.tsx + globals.css"]
        PAGES["Pages\nhome / login / search\nresearch/[id] / knowledge-graph / documents"]
        CLIENT["Typed API Client\nsrc/lib/api.ts"]
        AUTH2["Auth Helpers\nsrc/lib/auth.ts + localStorage"]
    end

    subgraph Tier2["Tier 2 — Backend (FastAPI :8001)"]
        ROUTES["API Routes\nauth / research / browse / documents"]
        WORKFLOW["LangGraph Workflow\n13 nodes"]
        STORES[("SQLite · Vector Store\nGraph Store · Redis")]
    end

    ANALYST["Analyst 🧑‍💼"] --> PAGES
    VIEWER["Viewer 👁️"] --> PAGES
    ADMIN["Admin 🔑"] --> PAGES

    PAGES --> CLIENT
    CLIENT -->|"Bearer JWT"| PROXY3["Rewrite Proxy"]
    PROXY3 --> ROUTES
    ROUTES --> WORKFLOW
    WORKFLOW --> STORES

    style Tier1 fill:#e3f2fd
    style Tier2 fill:#e8f5e9
```

---

## Design Decisions Summary

| Decision | Rationale |
|---------|-----------|
| App Router (not Pages Router) | Cleaner file-based routing; `use client` / `use server` split is explicit |
| Rewrite proxy instead of CORS headers | Browser-side; no need to configure CORS origins; cleaner URLs |
| TypeScript interfaces mirror Pydantic schemas | Type errors surface at build time, not at runtime in production |
| setInterval for polling | Simpler than WebSockets for this scale; stops itself when done |
| localStorage for JWT | Acceptable for a demo; swappable to httpOnly cookies for production |
| Role check in component (not middleware) | Sufficient for demo; production would add Next.js middleware |
