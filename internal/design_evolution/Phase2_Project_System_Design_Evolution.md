# Phase 2 — Project System Design Evolution

> This document traces how the system design grows across the four sub-tasks of Phase 2.
> Each diagram shows the state of the architecture **at the end of that sub-task**.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview of Phase 2 (Persistence and Seed Data)

Phase 2 adds memory to the runtime skeleton. By the end, the application can store research sessions,
retrieve structured records from a database, navigate a knowledge graph, and search through indexed documents.
No AI routing or retrieval logic is wired yet — this phase establishes the data layer those features will use.

| Sub-Task | What It Adds |
|----------|-------------|
| P2-1 | SQLAlchemy models, enums, and DB bootstrap (table creation at startup) |
| P2-2 | Repository layer — four typed librarians: Research, Document, Graph, Audit |
| P2-3 | Sample data files — JSON with 6 teams, 20 employees, 8 services, 10 customers, 12 incidents, 8 ADRs, 15 documents |
| P2-4 | Seed service (loads JSON → DB + graph) and document ingest bootstrap (parse → chunk → embed → store) |

---

## Design at P2-1 · SQLAlchemy Models, Enums, and DB Bootstrap

Before P2-1, nothing is persisted. After P2-1, the application has a typed, validated schema and creates
all tables at startup via a lifespan hook. No repositories or data exist yet — only the structure.

```mermaid
flowchart TD
    subgraph core ["backend/app/core/"]
        CFG["config.py\n(from Phase 1)"]
        DB["db.py\nSQLAlchemy engine\nAsyncSession factory\ncreate_all_tables()"]
    end

    subgraph models ["backend/app/models/"]
        BASE["Base (DeclarativeBase)"]
        ENUM["enums.py\nSessionStatus\nDocumentStatus\nUserRole\nSourceType\nAuditAction"]
        M1["research_session.py\nResearchSession\n• id UUID PK\n• question TEXT\n• status SessionStatus\n• answer TEXT nullable\n• created_at / updated_at\n• user_id FK"]
        M2["document.py\nDocument\n• id UUID PK\n• filename, content_type\n• status DocumentStatus\n• chunk_count INT\n• user_id FK"]
        M3["workflow_event.py\nWorkflowEvent\n• id UUID PK\n• session_id FK\n• node_name TEXT\n• payload JSONB\n• timestamp"]
        M4["audit_log.py\nAuditLog\n• id UUID PK\n• user_id FK\n• action AuditAction\n• resource_type TEXT\n• resource_id UUID\n• timestamp"]
    end

    subgraph database ["Database"]
        SQLITE["SQLite (dev/test)"]
        PG["PostgreSQL (production)"]
    end

    CFG -->|"DATABASE_URL"| DB
    DB --> BASE
    BASE --> M1 & M2 & M3 & M4
    ENUM --> M1 & M2 & M3 & M4
    DB -->|"create_all_tables() on startup"| SQLITE
    DB -.->|"same code, different URL"| PG
```

### Entity-Relationship Diagram (at end of P2-1)

```mermaid
erDiagram
    USERS {
        uuid id PK
        string email UK
        string hashed_password
        UserRole role
        datetime created_at
    }

    RESEARCH_SESSIONS {
        uuid id PK
        uuid user_id FK
        text question
        SessionStatus status
        text answer
        int corrective_rounds
        datetime created_at
        datetime updated_at
    }

    WORKFLOW_EVENTS {
        uuid id PK
        uuid session_id FK
        string node_name
        jsonb payload
        float duration_ms
        datetime timestamp
    }

    DOCUMENTS {
        uuid id PK
        uuid user_id FK
        string filename
        string content_type
        DocumentStatus status
        int chunk_count
        datetime created_at
    }

    AUDIT_LOGS {
        uuid id PK
        uuid user_id FK
        AuditAction action
        string resource_type
        uuid resource_id
        jsonb metadata
        datetime timestamp
    }

    USERS ||--o{ RESEARCH_SESSIONS : "creates"
    RESEARCH_SESSIONS ||--o{ WORKFLOW_EVENTS : "generates"
    USERS ||--o{ DOCUMENTS : "uploads"
    USERS ||--o{ AUDIT_LOGS : "triggers"
```

### State machine for ResearchSession

```mermaid
stateDiagram-v2
    [*] --> pending : POST /api/v1/research
    pending --> running : background task starts
    running --> completed : workflow succeeds
    running --> failed : workflow errors out
    completed --> [*]
    failed --> [*]
```

### Key design decisions at P2-1

| Decision | Why |
|----------|-----|
| `UUID` for all primary keys | No sequential IDs that leak record counts. Safe to generate anywhere without DB coordination. |
| SQLAlchemy async (`AsyncSession`) | FastAPI is async. Blocking DB calls would stall the event loop under load. |
| Enums as Python types + DB columns | Validation at the Python layer catches bad values before they reach the DB. |
| `Base.metadata.create_all()` in lifespan | Tables are created on first startup; subsequent starts are idempotent. No separate migration needed in development. |
| Same models work with SQLite and PostgreSQL | All SQL goes through SQLAlchemy's dialect abstraction — the production switch is one `.env` line. |

---

## Design at P2-2 · Repository Layer

P2-2 adds the repository classes that sit between the services layer and the database. The API and
agents layers must never query the database directly — they go through these typed librarians.

```mermaid
flowchart TD
    subgraph api_layer ["API Layer (backend/app/api/)"]
        A1["research.py"]
        A2["documents.py"]
    end

    subgraph service_layer ["Services Layer (backend/app/services/)"]
        S1["research_service.py"]
        S2["document_service.py"]
        S3["approval_service.py"]
    end

    subgraph repo_layer ["Repository Layer (backend/app/repositories/)"]
        R1["research_repository.py\nResearchRepository\n• create_session()\n• get_session(id)\n• update_status()\n• list_by_user()\n• append_event()"]
        R2["document_repository.py\nDocumentRepository\n• create_document()\n• get_document(id)\n• update_status()\n• list_all()\n• delete_document()"]
        R3["graph_repository.py\nGraphRepository\n• upsert_node()\n• upsert_edge()\n• get_node()\n• get_neighbors()"]
        R4["audit_repository.py\nAuditRepository\n• log_action()\n• get_audit_trail()"]
    end

    subgraph db ["Database"]
        TABLES["SQLite / PostgreSQL\ntables from P2-1"]
    end

    A1 & A2 -->|"call"| S1 & S2 & S3
    S1 -->|"uses"| R1 & R4
    S2 -->|"uses"| R2 & R3 & R4
    S3 -->|"uses"| R2 & R4
    R1 & R2 & R3 & R4 -->|"SQL via SQLAlchemy"| TABLES
```

### Import direction rule (enforced, not just recommended)

```mermaid
flowchart LR
    API["api/"] -->|"allowed"| SVC["services/"]
    SVC -->|"allowed"| REPO["repositories/"]
    REPO -->|"allowed"| MODELS["models/"]
    REPO -->|"allowed"| CORE["core/"]

    AGENTS["agents/"] -->|"allowed"| CORE
    RAG["rag/"] -->|"allowed"| CORE

    AGENTS -->|"FORBIDDEN"| REPO
    RAG -->|"FORBIDDEN"| REPO
    CORE -->|"FORBIDDEN"| AGENTS
```

### Repository method signature pattern

Every repository follows the same interface contract, making them predictable to callers:

```mermaid
classDiagram
    class ResearchRepository {
        +db: AsyncSession
        +create_session(question, user_id) ResearchSession
        +get_session(session_id) ResearchSession | None
        +update_status(session_id, status, answer) ResearchSession
        +list_by_user(user_id, limit, offset) list~ResearchSession~
        +append_event(session_id, node_name, payload) WorkflowEvent
    }

    class DocumentRepository {
        +db: AsyncSession
        +create_document(filename, content_type, user_id) Document
        +get_document(document_id) Document | None
        +update_status(document_id, status, chunk_count) Document
        +list_all(limit, offset) list~Document~
        +delete_document(document_id) None
    }

    class GraphRepository {
        +db: AsyncSession
        +upsert_node(entity_type, entity_id, properties) GraphNode
        +upsert_edge(src_id, rel_type, dst_id, properties) GraphEdge
        +get_node(entity_id) GraphNode | None
        +get_neighbors(entity_id, rel_type) list~GraphNode~
    }

    class AuditRepository {
        +db: AsyncSession
        +log_action(user_id, action, resource_type, resource_id, metadata) AuditLog
        +get_audit_trail(resource_id) list~AuditLog~
    }
```

### Key design decisions at P2-2

| Decision | Why |
|----------|-----|
| Repository per domain area, not per table | Repositories map to business concepts (`Research`, `Document`), not to tables. Some repos touch multiple tables. |
| All repos receive `AsyncSession` via dependency injection | Tests can pass a test session without patching. Repositories never create their own DB connections. |
| Repositories return domain model instances, not raw dicts | Callers work with typed objects. JSON serialisation happens at the API layer, not in repositories. |
| `graph_repository` stores entity nodes in the relational DB | The seed graph is reconstructed in the in-memory GraphStore at startup. The relational record is the durable backup. |

---

## Design at P2-3 · Sample Data Files

P2-3 adds the JSON data files. No code changes — this is content. The design decision is what data
to include and how to structure the relationships so the canonical question requires all three retrieval paths.

```mermaid
graph LR
    subgraph data_files ["sample_data/ (JSON files)"]
        T["teams.json\n6 teams"]
        E["employees.json\n20 employees"]
        S["services.json\n8 services"]
        C["customers.json\n10 customers"]
        I["incidents.json\n12 incidents"]
        D["decisions.json\nADRs + decisions"]
        P["projects.json\n6 projects"]
        TK["tickets.json\n15 tickets"]
        OM["organizational_memory.json\nfiscal calendar + org metadata"]
    end

    subgraph documents ["sample_data/documents/ (Markdown files)"]
        PM["postmortems/\n4 postmortem docs"]
        ADR["adrs/\n3 ADR docs"]
        POL["policies/\n3 policy docs"]
        MN["meeting_notes/\n2 meeting notes"]
        RB["runbook.md"]
        QR["quarterly_reliability_summary.md"]
        HV["vendor-note-processor-update.md\n⚠️ deliberate prompt injection"]
    end

    T -->|"owns"| S
    E -->|"belongs to"| T
    S -->|"involved in"| I
    I -->|"impacted"| C
    I -->|"led to"| D
    D -->|"documented in"| ADR
    I -->|"documented in"| PM
```

### How the canonical question requires all three paths

```mermaid
flowchart TD
    Q["Canonical Question:\nWhich customers were impacted by Payments API\nlast quarter, what incidents occurred, which\nteams own those services, and what decisions\nwere taken to prevent recurrence?"]

    SQ1["Sub-question 1:\nWhich customers were impacted?"]
    SQ2["Sub-question 2:\nWhat incidents occurred?"]
    SQ3["Sub-question 3:\nWhich teams own those services?"]
    SQ4["Sub-question 4:\nWhat decisions prevent recurrence?"]

    PATH_GRAPH["Graph traversal\n(Incident)→[:IMPACTED]→(Customer)"]
    PATH_SQL["SQL query\nSELECT * FROM incidents\nWHERE service='Payments API'\nAND date > last_quarter_start"]
    PATH_GRAPH2["Graph traversal\n(Service)→[:OWNED_BY]→(Team)"]
    PATH_HYBRID["Vector search (postmortems)\n+ Graph traversal (ADR links)"]

    Q --> SQ1 & SQ2 & SQ3 & SQ4
    SQ1 --> PATH_GRAPH
    SQ2 --> PATH_SQL
    SQ3 --> PATH_GRAPH2
    SQ4 --> PATH_HYBRID
```

---

## Design at P2-4 · Seed Service and Document Ingest Bootstrap (Full Phase 2 Picture)

P2-4 wires the data into the running system. At startup (or via `make seed-graph` / `make ingest`),
the system populates both the relational database and the in-memory stores.

### Complete Phase 2 Architecture

```mermaid
flowchart TD
    subgraph startup ["Application Startup (lifespan hook)"]
        SEED["seed_service.py\nSeedService.run()"]
        INGEST["ingest.py\nDocumentIngestService.run()"]
    end

    subgraph data_sources ["Data Sources"]
        JSON["sample_data/*.json\n(structured records)"]
        DOCS["sample_data/documents/*.md\n(unstructured text)"]
    end

    subgraph processing ["Processing Pipeline"]
        PARSE["Parser\nread markdown / PDF / txt\nextract raw text"]
        CHUNK["Chunker\nsplit text into ~300-token chunks\noverlap 50 tokens"]
        EMBED["Embedder\nget_embedding_model()\nconvert chunk → float vector"]
        GUARD["Guardrails\ndetect prompt injection\nflag hostile content"]
    end

    subgraph stores ["Storage Layer"]
        DB["SQLite / PostgreSQL\n(ResearchSession, Document,\nGraphNode, GraphEdge, AuditLog)"]
        VECTOR["VectorStore\n(in-memory or Qdrant)\n70 chunks → embedded + stored"]
        GRAPH["GraphStore\n(in-memory or Neo4j)\n85 nodes, 260 edges"]
        REDIS["Redis / fakeredis\n(cache layer)"]
    end

    JSON -->|"read by"| SEED
    SEED -->|"upsert records"| DB
    SEED -->|"build entity nodes + edges"| GRAPH

    DOCS -->|"read by"| INGEST
    INGEST --> PARSE --> CHUNK
    CHUNK --> EMBED
    EMBED --> VECTOR
    CHUNK --> GUARD
    GUARD -->|"flagged chunks"| DB

    startup --> SEED & INGEST
```

### Document ingest pipeline — step by step

```mermaid
sequenceDiagram
    participant CLI as make ingest
    participant ING as DocumentIngestService
    participant DOC as sample_data/documents/
    participant REPO as DocumentRepository
    participant PARSE as Parser
    participant CHUNK as Chunker
    participant EMBED as EmbeddingModel
    participant VS as VectorStore
    participant GRD as Guardrails

    CLI->>ING: run()
    ING->>DOC: list all .md / .txt / .pdf files
    loop for each document
        ING->>REPO: create_document(filename, content_type)
        ING->>PARSE: parse(file_path) → raw_text
        ING->>CHUNK: chunk(raw_text) → [Chunk, Chunk, ...]
        loop for each chunk
            ING->>GRD: scan_for_injection(chunk.text)
            GRD-->>ING: safe | flagged
            ING->>EMBED: embed(chunk.text) → vector[1536]
            ING->>VS: upsert(chunk_id, vector, metadata)
        end
        ING->>REPO: update_status(doc_id, "indexed", chunk_count)
    end
    ING-->>CLI: 70 chunks stored
```

### File map at the end of Phase 2

```mermaid
mindmap
  root((NovaEnterprise Phase 2))
    backend
      app
        core
          config.py
          db.py
          logging.py
        api
          health.py
        middleware
          request_context.py
        models
          base.py
          enums.py
          research_session.py
          document.py
          workflow_event.py
          audit_log.py
        repositories
          research_repository.py
          document_repository.py
          graph_repository.py
          audit_repository.py
        services
          seed_service.py
        main.py
    rag
      ingest.py
    sample_data
      teams_json
      employees_json
      services_json
      customers_json
      incidents_json
      decisions_json
      documents
        postmortems
        adrs
        policies
        vendor_note_hostile
    tests
      conftest.py
      unit
        test_models.py
        test_repositories.py
```

---

## Evolution Summary

| Sub-task | What Exists | Stores Populated | Testable? |
|----------|------------|-----------------|-----------|
| Before Phase 2 | Skeleton only (Phase 1) | Nothing | Health only |
| After P2-1 | Models + empty tables | Tables created, 0 rows | Schema tests |
| After P2-2 | Full repository layer | Tables created, 0 rows | CRUD tests with SQLite |
| After P2-3 | Repositories + JSON files | Files on disk, not yet loaded | File format tests |
| After P2-4 | Complete persistence layer | DB rows + 70 vector chunks + 85 graph nodes | Full integration tests |

---

## Design Principles Established in Phase 2

```mermaid
flowchart LR
    P2["Phase 2 Principles"]

    P2 --> A["Repository pattern\nAll SQL in one layer,\nnever scattered across the codebase"]
    P2 --> B["Enum-guarded state\nStatus fields can only hold\nvalid transitions"]
    P2 --> C["Same models, two engines\nSQLite for dev/test,\nPostgreSQL for production"]
    P2 --> D["Data-driven demo\nSeed data proves all\nretrieval paths work"]
    P2 --> E["Security-aware ingest\nPrompt injection detected\nat index time, not query time"]

    A -.->|"relied on by"| F["Services (Phase 3+)"]
    B -.->|"enforced by"| G["SQLAlchemy Column(Enum)"]
    C -.->|"enabled by"| H["SQLAlchemy dialect abstraction"]
    D -.->|"verified by"| I["make demo canonical question"]
    E -.->|"hardened in"| J["Guardrails (Phase 7)"]
```
