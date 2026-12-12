# Phase 12 — Project System Design Evolution

> This document traces how the system design grows across the three sub-tasks of Phase 12.
> Each diagram shows the state of the architecture **at the end of that sub-task**.

---

## Overview of Phase 12 (Document Management and Approval Gate)

Phase 12 adds the document lifecycle management layer on top of the already-built
research workflow. The key design constraint is CLAUDE.md invariant 10:
*No autonomous destructive actions* — every delete must pass through an approval gate.

| Sub-Task | Component | Key Capability |
|----------|-----------|---------------|
| P12-1 | `api/documents.py` upload route | File validation + storage |
| P12-2 | `services/approval_service.py` | Approval state machine |
| P12-3 | Delete route + approve/reject routes | Full CRUD with gate |

---

## System State Inherited from Phase 11

After Phase 11, the platform has a complete research workflow. Documents are indexed
at startup but cannot be managed at runtime — no upload, no delete.

```mermaid
flowchart LR
    subgraph Backend["Backend (Phases 1–11)"]
        API["FastAPI\n/research /browse /auth /health"]
        WORKFLOW["LangGraph\n13-node workflow"]
        RAG["RAG Pipeline\nvector + sql + graph"]
        DOCS_STATIC["Documents\n(indexed at startup only)"]
    end

    note["Gap: documents can be searched but not uploaded, managed, or deleted"]
    style note fill:#fff9c4
    style DOCS_STATIC fill:#ffe0e0
```

---

## P12-1: Upload Route Added

The first sub-task adds the ability to upload documents at runtime. Two validation
layers run before storage: extension allowlist and size cap.

```mermaid
flowchart TD
    subgraph Upload["POST /api/v1/documents/upload"]
        EXT{"Extension\nin allowed set?\n.md .txt .pdf"}
        SIZE{"Size\n≤ MAX_UPLOAD_MB\n(5 MB)"}
        STORE["Store document\nin-memory / DB"]
        R201["201 Created\n{document_id, status: indexed}"]
        R422["422 Unprocessable\nExtension not allowed"]
        R413["413 Payload Too Large\nFile exceeds size limit"]
    end

    subgraph RBAC["RBAC Guard (Phase 3)"]
        ROLE{"Role ≥ analyst?"}
        R403["403 Forbidden"]
    end

    REQ([Analyst POST request]) --> ROLE
    ROLE -- "viewer" --> R403
    ROLE -- "analyst/admin" --> EXT
    EXT -- "not in allowlist" --> R422
    EXT -- "OK" --> SIZE
    SIZE -- "> 5 MB" --> R413
    SIZE -- "OK" --> STORE
    STORE --> R201

    style Upload fill:#e8f5e9
    style RBAC fill:#e3f2fd
```

**New files added in P12-1:**
- `backend/app/api/documents.py` — upload route and document store
- `backend/app/schemas/documents.py` — `DocumentOut`, `DocumentUploadOut`, `DocumentListOut`

---

## P12-2: Approval Service Added

The second sub-task introduces the approval state machine. The service manages
approval requests independently of the HTTP layer — it has no FastAPI imports.

```mermaid
stateDiagram-v2
    [*] --> pending : create_request()
    pending --> approved : decide("approved")
    pending --> rejected : decide("rejected")
    approved --> [*] : action executed
    rejected --> [*] : no action taken

    note right of pending
        Approval requests sit here
        until an admin decides.
        Only pending requests
        can transition.
    end note
```

```mermaid
flowchart LR
    subgraph ApprovalService["services/approval_service.py — NEW P12-2"]
        CREATE["create_request(action, resource_id, requested_by)\n→ request_id"]
        DECIDE["decide(request_id, decision, decided_by)\n→ updated request"]
        GET["get_request / get_requests_for_resource / list_pending"]
        STORE_A["_requests: dict[str, dict]\n(in-memory — offline mode)"]
    end

    CREATE --> STORE_A
    DECIDE --> STORE_A
    GET --> STORE_A

    style ApprovalService fill:#e8f5e9
```

**Key design choices:**
- `ApprovalService` is not a FastAPI dependency — it is a plain Python class with an `@lru_cache` singleton getter
- Decision is idempotent: calling `decide()` on an already-decided request returns the existing decision without changing it
- Production path: replace `_requests` dict with a DB table + write to audit log on every state change

---

## P12-3: Full Document Management with Approval Gate

The third sub-task wires together the approval service, the delete route, and the
admin approve/reject routes into the complete document lifecycle.

```mermaid
flowchart TD
    subgraph Roles["Roles & What They Can Do"]
        V["Viewer\nGET /documents\nGET /{id}/approval-status"]
        AN["Analyst\n+ POST /upload\n+ DELETE /{id}"]
        AD["Admin\n+ POST /requests/{id}/approve\n+ POST /requests/{id}/reject"]
    end

    subgraph DeleteFlow["Delete Document Lifecycle — NEW P12-3"]
        D1["Analyst:\nDELETE /documents/{doc_id}"]
        D2["ApprovalService:\ncreate_request(delete_document, doc_id)"]
        D3["Returns 202 Accepted\n{request_id, status: pending}"]
        D4{"Admin decision"}
        D5A["POST /requests/{id}/approve\n→ execute delete\n→ 200 OK"]
        D5B["POST /requests/{id}/reject\n→ no change\n→ 200 OK"]
    end

    D1 --> D2 --> D3
    D3 --> D4
    D4 -- "approve" --> D5A
    D4 -- "reject" --> D5B

    style DeleteFlow fill:#e8f5e9
    style Roles fill:#e3f2fd
```

---

## Complete Phase 12 Architecture

```mermaid
flowchart LR
    subgraph Client["Client (Browser / API consumer)"]
        C1["POST /upload"]
        C2["DELETE /{doc_id}"]
        C3["POST /requests/{id}/approve"]
        C4["POST /requests/{id}/reject"]
        C5["GET /documents"]
    end

    subgraph API_Layer["backend/app/api/documents.py"]
        R_UP["upload_document()\nvalidate ext + size → store"]
        R_DEL["request_document_delete()\n→ approval_svc.create_request()"]
        R_APR["approve_document_request()\n→ approval_svc.decide('approved')"]
        R_REJ["reject_document_request()\n→ approval_svc.decide('rejected')"]
        R_LIST["list_documents()"]
    end

    subgraph Services["backend/app/services/approval_service.py"]
        SVC["ApprovalService\n_requests: dict"]
    end

    subgraph Storage["In-memory / DB"]
        DOCSTORE["_documents dict\nDocumentOut objects"]
    end

    subgraph Security["backend/app/core/security.py (Phase 3)"]
        RBAC["require_role()\nviewer / analyst / admin"]
    end

    C1 --> R_UP --> DOCSTORE
    C2 --> R_DEL --> SVC
    C3 --> R_APR --> SVC
    R_APR -- "if approved: pop doc" --> DOCSTORE
    C4 --> R_REJ --> SVC
    C5 --> R_LIST --> DOCSTORE

    RBAC -.-> R_UP
    RBAC -.-> R_DEL
    RBAC -.-> R_APR
    RBAC -.-> R_REJ
    RBAC -.-> R_LIST

    style API_Layer fill:#e8f5e9
    style Services fill:#fff3e0
    style Storage fill:#e3f2fd
    style Security fill:#fce4ec
```

---

## Design Decisions Summary

| Decision | Alternative Considered | Why This Choice |
|----------|----------------------|-----------------|
| Approval gate for deletes | Allow direct delete | CLAUDE.md invariant 10 — no autonomous destructive actions |
| 202 Accepted for delete request | 200 OK | The action is not complete; 202 is semantically correct |
| In-memory document store | DB-backed from day one | Keeps offline-first (make test passes with no DB) |
| `@lru_cache` singleton for `ApprovalService` | Dependency injection | Simpler; production path uses a DB anyway |
| Extension allowlist | MIME-type sniffing | MIME types can be spoofed; extension + size is simpler and sufficient |

**Status:** Completed ✅
