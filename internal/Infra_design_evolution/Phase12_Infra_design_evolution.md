# Phase 12 — Infrastructure Design Evolution

> This document explains the infrastructure wiring, component routing, and
> storage topology changes introduced in Phase 12 (Document Management and Approval Gate).
> Phase 12 adds a new API surface layer and introduces the first service-layer component
> (`ApprovalService`) that sits between the API and storage.

---

## Infrastructure Baseline (Phases 1–11)

After Phase 11, all components are connected in one process. The backend exposes four
route groups. Documents exist only as files indexed at startup — there is no runtime
document management API.

```mermaid
graph LR
    subgraph Process["Single App Process (Phases 1–11)"]
        subgraph API_Old["FastAPI routers"]
            H["/health"]
            AU["/auth"]
            BR["/browse"]
            RE["/research"]
        end
        subgraph Core_Old["Core services"]
            LLM_O["LLM"]
            REDIS_O["Redis/fakeredis"]
            DB_O["SQLite"]
            VEC_O["VectorStore"]
            GR_O["GraphStore"]
        end
    end

    note["Gap: no /documents route exists yet"]
    style note fill:#fff9c4
```

---

## P12-1: Upload Route Added — New Inbound Path

The upload route is a new inbound traffic path. It introduces `multipart/form-data`
as a content type (all existing routes use `application/json`).

```mermaid
graph TD
    subgraph Client_12["HTTP Client"]
        C_UP["POST /api/v1/documents/upload\nContent-Type: multipart/form-data\nAuthorization: Bearer <token>"]
    end

    subgraph FastAPI_12["FastAPI (backend/app/api/documents.py) — NEW"]
        MW_12["RequestContextMiddleware\n→ X-Request-ID stamped"]
        RATE_12["RateLimitMiddleware\n→ token bucket check"]
        AUDIT_12["AuditMiddleware\n→ logs POST"]
        RBAC_12["require_role('analyst','admin')\n→ 403 if viewer"]
        EXT_CHECK["Extension validation\n{.md, .txt, .pdf}"]
        SIZE_CHECK["Size validation\n≤ 5 MB"]
        DOC_STORE["_documents dict\nDocumentOut stored"]
    end

    C_UP --> MW_12 --> RATE_12 --> AUDIT_12 --> RBAC_12
    RBAC_12 -->|"viewer"| R403_12["403 Forbidden"]
    RBAC_12 -->|"analyst/admin"| EXT_CHECK
    EXT_CHECK -->|"bad ext"| R422_12["422 Unprocessable"]
    EXT_CHECK -->|"ok"| SIZE_CHECK
    SIZE_CHECK -->|"> 5 MB"| R413_12["413 Payload Too Large"]
    SIZE_CHECK -->|"ok"| DOC_STORE --> R201_12["201 Created\n{document_id}"]

    style FastAPI_12 fill:#e8f5e9
```

**Network topology change:** The upload endpoint reads a binary file body, so the
Starlette `python-multipart` parser runs before the route handler. No new network
ports or services are added.

---

## P12-2: Approval Service — New In-Process Service Layer

The `ApprovalService` is not a network service. It lives inside the same Python
process as the API, instantiated once via `@lru_cache`. This diagram shows the
in-process service topology.

```mermaid
graph LR
    subgraph Process_12["App Process — after P12-2"]
        subgraph API_12b["FastAPI routers"]
            H2["/health"]
            AU2["/auth"]
            BR2["/browse"]
            RE2["/research"]
            DOC2["/documents (NEW P12-1)"]
        end

        subgraph Services["services/ — NEW P12-2"]
            APPSVC["ApprovalService\nlru_cache singleton\n_requests: dict[str, dict]"]
        end

        subgraph Core2["Core / Storage"]
            REDIS2["Redis/fakeredis"]
            DB2["SQLite"]
            VEC2["VectorStore"]
            GR2["GraphStore"]
            DOCDICT["_documents dict\n(in-memory)"]
        end
    end

    DOC2 -->|"create_request()"| APPSVC
    DOC2 -->|"decide()"| APPSVC
    APPSVC --> DOCDICT

    style Services fill:#fff3e0
    style DOC2 fill:#e8f5e9
```

**Key infrastructure note:** `ApprovalService` is intentionally **not** a FastAPI
dependency injected via `Depends()`. It is a plain Python singleton. This keeps
the approval logic testable in unit tests without spinning up FastAPI.

Production upgrade path: replace `_requests: dict` with an SQLAlchemy model and
write each state transition to an audit log table.

---

## P12-3: Full Approval Gate — Complete Request Routing

The third sub-task adds the delete, approve, and reject routes. This diagram shows
all document-related request paths end-to-end.

```mermaid
sequenceDiagram
    participant Analyst
    participant Admin
    participant API as FastAPI /documents
    participant ApprovalSvc as ApprovalService
    participant DocStore as _documents dict

    Note over Analyst,DocStore: Upload flow
    Analyst->>API: POST /upload (file.md, 50 KB)
    API->>API: check ext=.md ✓, size=50KB ✓
    API->>DocStore: store DocumentOut{id="d1"}
    API-->>Analyst: 201 {document_id: "d1"}

    Note over Analyst,DocStore: Delete request flow
    Analyst->>API: DELETE /documents/d1
    API->>ApprovalSvc: create_request(delete_document, "d1")
    ApprovalSvc-->>API: request_id="r1", status=pending
    API-->>Analyst: 202 {request_id: "r1", status: pending}

    Note over Admin,DocStore: Admin approves
    Admin->>API: POST /requests/r1/approve
    API->>ApprovalSvc: decide("r1", "approved", admin_id)
    ApprovalSvc-->>API: {status: approved}
    API->>DocStore: pop("d1")
    API-->>Admin: 200 {status: approved}

    Note over Admin,DocStore: Alternative — admin rejects
    Admin->>API: POST /requests/r1/reject
    API->>ApprovalSvc: decide("r1", "rejected", admin_id)
    ApprovalSvc-->>API: {status: rejected}
    Note right of DocStore: Document d1 unchanged
    API-->>Admin: 200 {status: rejected}
```

---

## Complete Phase 12 Infrastructure Wiring

```mermaid
graph TB
    subgraph Internet["External Clients"]
        V_C["Viewer browser"]
        AN_C["Analyst browser"]
        AD_C["Admin browser"]
    end

    subgraph FastAPI_Full["FastAPI (port :8001)"]
        subgraph Middleware_Stack["Middleware Stack (innermost→outermost)"]
            RLM["RateLimitMiddleware\n120 req/min via Redis"]
            AM["AuditMiddleware\nlogs mutating requests"]
            RCM["RequestContextMiddleware\nX-Request-ID header"]
        end

        subgraph Routers["Routers"]
            DOC_R["/documents\n(NEW P12)"]
            HEALTH_R["/health"]
            AUTH_R["/auth"]
            BROWSE_R["/browse"]
            RESEARCH_R["/research"]
        end

        subgraph Security_Layer["Security (Phase 3)"]
            RBAC_L["require_role()\nJWT decode → role check"]
        end
    end

    subgraph Services_Layer["Services Layer (NEW P12-2)"]
        APPSVC_F["ApprovalService\n@lru_cache singleton"]
    end

    subgraph Storage_Layer["Storage"]
        DOC_MEM["_documents dict\n(in-memory)"]
        REDIS_L["fakeredis\n(rate limit + memory)"]
        SQLITE_L["SQLite\n(sessions, audit)"]
    end

    V_C -->|"GET /documents"| RCM --> AM --> RLM --> DOC_R
    AN_C -->|"POST /upload\nDELETE /{id}"| RCM
    AD_C -->|"POST /requests/{id}/approve|reject"| RCM

    DOC_R --> RBAC_L
    RBAC_L -->|"viewer: list only"| DOC_MEM
    RBAC_L -->|"analyst: upload + delete"| APPSVC_F
    RBAC_L -->|"admin: approve + reject"| APPSVC_F
    APPSVC_F -->|"on approved delete"| DOC_MEM

    RLM --> REDIS_L
    AM --> SQLITE_L

    style Services_Layer fill:#fff3e0
    style DOC_R fill:#e8f5e9
    style RBAC_L fill:#fce4ec
```

---

## Port and Network Summary

| Component | Port | Protocol | Change in Phase 12 |
|-----------|------|----------|--------------------|
| FastAPI backend | 8001 | HTTP/1.1 | New routes added under `/api/v1/documents` |
| fakeredis | in-process | — | No change |
| SQLite | file system | — | No change |
| VectorStore | in-process | — | No change |
| GraphStore | in-process | — | No change |
| ApprovalService | in-process | — | **NEW** — in-process singleton |

No new ports. No new network services. All changes are within the existing
single-process FastAPI application.

---

## Production Upgrade Path

```mermaid
graph LR
    subgraph Dev["Development (Phase 12)"]
        D1["_documents: dict\nin-memory"]
        D2["ApprovalService._requests: dict\nin-memory"]
    end

    subgraph Prod["Production"]
        P1["DocumentRepository\nSQLAlchemy → PostgreSQL\n+ S3 for file bytes"]
        P2["ApprovalRepository\nSQLAlchemy → PostgreSQL\n+ audit_log table"]
        P3["Background worker\nCelery task on approve\n→ async file deletion"]
    end

    D1 -->|"swap"| P1
    D2 -->|"swap"| P2
    P2 -->|"trigger"| P3

    style Dev fill:#e8f5e9
    style Prod fill:#e3f2fd
```

**Status:** Completed ✅
