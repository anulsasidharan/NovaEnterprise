# Phase 2 — Infrastructure Design Evolution

> This document explains the infrastructure wiring, component routing, and data-layer connections
> introduced in Phase 2 (Persistence and Seed Data). Each sub-task is illustrated with Mermaid
> diagrams and plain-language explanations.
>
> **Scope of Phase 2 infrastructure:** Still no Docker Compose (Phase 14). Phase 2 infrastructure
> is the *data-layer wiring* — how the application connects to its databases, how data flows through
> the ingest pipeline, and how the stores are populated at startup. The Phase 1 HTTP process model
> remains unchanged; this phase adds the storage subsystem beneath it.

---

## 1. What "Infrastructure" Means in Phase 2

Phase 1 set up the process model: one Python process, one port (`:8001`), no network services beyond the
application itself.

Phase 2 adds the **storage tier**:

| Store | Phase 2 adapter | Production adapter |
|-------|----------------|--------------------|
| Relational (records) | SQLite (file) | PostgreSQL |
| Vector (embeddings) | In-memory Python dict | Qdrant |
| Graph (entities + edges) | In-memory Python dict | Neo4j |
| Cache | fakeredis (in-process) | Redis |

In Phase 2, all four stores are still running **inside the same Python process** — no network calls, no
separate server processes. This is intentional: `make test` and `make demo` must work offline.

---

## Infrastructure at P2-1 · Database Models and DB Bootstrap

### How the SQLAlchemy engine is wired to the application

```mermaid
flowchart TD
    subgraph disk ["File System"]
        ENV[".env\nDATABASE_URL=sqlite+aiosqlite:///./data/enterprise.db"]
    end

    subgraph process ["Python Process"]
        subgraph core ["backend/app/core/"]
            CFG["config.py\nSettings.database_url"]
            DB["db.py\ncreate_async_engine(database_url)\nAsyncSessionLocal = sessionmaker(engine)\nasync def get_db() → AsyncSession"]
        end

        subgraph models ["backend/app/models/"]
            BASE["Base (DeclarativeBase)"]
            M1["ResearchSession"]
            M2["Document"]
            M3["WorkflowEvent"]
            M4["AuditLog"]
        end

        subgraph lifecycle ["FastAPI lifespan hook"]
            LIFE["startup:\nasync with engine.begin() as conn:\n    await conn.run_sync(Base.metadata.create_all)"]
        end
    end

    subgraph database ["SQLite file (dev)"]
        DB_FILE["data/enterprise.db\ntables: research_sessions,\ndocuments, workflow_events, audit_logs"]
    end

    ENV -->|"read by python-dotenv"| CFG
    CFG -->|"database_url"| DB
    DB --> BASE
    BASE --> M1 & M2 & M3 & M4
    LIFE -->|"create_all_tables()"| DB_FILE
```

### Database engine selection based on environment

```mermaid
flowchart LR
    subgraph config_check ["Config.database_url"]
        URL{"DATABASE_URL\nvalue"}
    end

    subgraph engines ["SQLAlchemy Engine"]
        SQLITE["sqlite+aiosqlite://\n./data/enterprise.db\nFile-based, no server"]
        PG["postgresql+asyncpg://\nuser:pass@host:5432/db\nServer-based, remote"]
    end

    URL -->|"sqlite+..."| SQLITE
    URL -->|"postgresql+..."| PG

    SQLITE -->|"used in"| DEV["dev + test"]
    PG -->|"used in"| PROD["production"]
```

### Table creation sequence (dependency order)

```mermaid
sequenceDiagram
    participant LIFE as lifespan hook
    participant ENGINE as SQLAlchemy Engine
    participant DB as SQLite file

    LIFE->>ENGINE: Base.metadata.create_all(conn)
    Note over ENGINE: SQLAlchemy topologically sorts<br/>tables by their foreign keys

    ENGINE->>DB: CREATE TABLE IF NOT EXISTS users (...)
    ENGINE->>DB: CREATE TABLE IF NOT EXISTS research_sessions (..., user_id FK → users)
    ENGINE->>DB: CREATE TABLE IF NOT EXISTS documents (..., user_id FK → users)
    ENGINE->>DB: CREATE TABLE IF NOT EXISTS workflow_events (..., session_id FK → research_sessions)
    ENGINE->>DB: CREATE TABLE IF NOT EXISTS audit_logs (..., user_id FK → users)

    DB-->>ENGINE: tables created
    ENGINE-->>LIFE: done
    Note over LIFE: app is now ready to accept requests
```

---

## Infrastructure at P2-2 · Repository Layer Wiring

### How a request reaches the database (dependency injection chain)

```mermaid
flowchart TD
    subgraph request ["HTTP Request"]
        REQ["POST /api/v1/research\n{question: '...'}"]
    end

    subgraph fastapi ["FastAPI Dependency Injection"]
        DI["Depends(get_db)\n→ creates AsyncSession\nfor this request"]
    end

    subgraph api ["api/research.py"]
        ROUTE["async def create_research(\n  body: ResearchRequest,\n  db: AsyncSession = Depends(get_db),\n  current_user = Depends(require_role('analyst'))\n)"]
    end

    subgraph service ["services/research_service.py"]
        SVC["research_service.create_session(\n  question=body.question,\n  user_id=current_user.id,\n  db=db\n)"]
    end

    subgraph repo ["repositories/research_repository.py"]
        REPO_CREATE["session = ResearchSession(\n  question=question,\n  user_id=user_id,\n  status=SessionStatus.pending\n)\ndb.add(session)\nawait db.commit()\nreturn session"]
    end

    subgraph db ["SQLite / PostgreSQL"]
        INSERT["INSERT INTO research_sessions ..."]
    end

    REQ --> DI --> ROUTE
    ROUTE -->|"passes db session"| SVC
    SVC -->|"passes db session"| REPO_CREATE
    REPO_CREATE --> INSERT
```

### Session lifecycle per request

```mermaid
sequenceDiagram
    participant CLIENT as HTTP Client
    participant FASTAPI as FastAPI
    participant DI as get_db()
    participant REPO as Repository
    participant DB as SQLite

    CLIENT->>FASTAPI: POST /api/v1/research

    FASTAPI->>DI: Depends(get_db)
    DI->>DB: BEGIN transaction
    DI-->>FASTAPI: AsyncSession

    FASTAPI->>REPO: create_session(question, user_id, db=session)
    REPO->>DB: INSERT INTO research_sessions
    REPO-->>FASTAPI: ResearchSession object

    FASTAPI-->>CLIENT: 202 {session_id, status: "pending"}

    Note over DI,DB: FastAPI closes session after response
    DI->>DB: COMMIT (or ROLLBACK on exception)
    DI->>DB: close connection (returned to pool)
```

### Repository isolation in tests

```mermaid
flowchart LR
    subgraph test ["Test (pytest)"]
        TF["sqlite_db fixture\nSQLite in-memory or /tmp\ntransaction per test"]
        TC["test_client\nhttpx.AsyncClient"]
    end

    subgraph app_test ["App under test"]
        REPO["ResearchRepository\n(same code as production)"]
    end

    subgraph test_db ["Test Database"]
        SQLITE_MEM["SQLite (in-memory or file)\ncreated fresh per test\ntransaction rolled back after"]
    end

    TF -->|"injects test session"| TC
    TC -->|"routes through real app"| REPO
    REPO -->|"writes to"| SQLITE_MEM
    SQLITE_MEM -.->|"rolled back after test"| SQLITE_MEM
```

---

## Infrastructure at P2-3 · Sample Data Files

### Where data files live and how they relate

```mermaid
flowchart TD
    subgraph repo_root ["Repository root"]
        subgraph sample_data ["sample_data/"]
            subgraph json_files ["JSON records"]
                TJ["teams.json"]
                EJ["employees.json"]
                SJ["services.json"]
                CJ["customers.json"]
                IJ["incidents.json"]
                DJ["decisions.json"]
                PJ["projects.json"]
                TKJ["tickets.json"]
                OM["organizational_memory.json\n(fiscal calendar)"]
            end

            subgraph doc_files ["documents/"]
                PM["postmortems/\n4 × .md"]
                ADRD["adrs/\n3 × .md"]
                POL["policies/\n3 × .md"]
                MN["meeting_notes/\n2 × .md"]
                RB["runbook.md"]
                QR["quarterly_reliability_summary.md"]
                HV["vendor-note-processor-update.md\n⚠️ prompt injection"]
            end
        end
    end

    TJ & EJ & SJ & CJ & IJ & DJ & PJ & TKJ & OM -->|"loaded by"| SEED["SeedService (P2-4)"]
    PM & ADRD & POL & MN & RB & QR & HV -->|"ingested by"| INGEST["DocumentIngestService (P2-4)"]
```

### Relationship graph encoded in the seed data

```mermaid
graph LR
    PT["Payments Team"]
    PA["Payments API"]
    IS["Identity Service"]
    C1["Enterprise Customer A"]
    C2["Enterprise Customer B"]
    C3["Mid-Market Customer C"]
    INC1["Incident #3\nPayments API outage Q3"]
    INC2["Incident #7\nPayments API degradation Q3"]
    DEC1["Decision: DB connection pooling\nADR-005"]
    DEC2["Decision: Circuit breaker pattern\nADR-006"]

    PT -->|"OWNS"| PA
    PT -->|"OWNS"| IS
    PA -->|"INVOLVED_IN"| INC1
    PA -->|"INVOLVED_IN"| INC2
    INC1 -->|"IMPACTED"| C1
    INC1 -->|"IMPACTED"| C2
    INC2 -->|"IMPACTED"| C1
    INC2 -->|"IMPACTED"| C3
    INC1 -->|"LED_TO"| DEC1
    INC2 -->|"LED_TO"| DEC2
```

> This graph structure is what allows the canonical question to be answered with Cypher traversals rather
> than just SQL queries. The relationships are explicitly modelled, not implied.

---

## Infrastructure at P2-4 · Seed Service and Document Ingest (Full Phase 2 Picture)

### Startup sequence: how stores are populated

```mermaid
sequenceDiagram
    participant CLI as make demo / make backend
    participant MAIN as main.py (lifespan)
    participant DB_BOOT as db.py (create_all_tables)
    participant SEED as SeedService
    participant INGEST as DocumentIngestService
    participant RELDB as SQLite
    participant GS as GraphStore (in-memory)
    participant VS as VectorStore (in-memory)

    CLI->>MAIN: uvicorn startup

    MAIN->>DB_BOOT: create_all_tables()
    DB_BOOT->>RELDB: CREATE TABLE IF NOT EXISTS ...
    RELDB-->>DB_BOOT: done

    MAIN->>SEED: SeedService.run()
    SEED->>RELDB: INSERT teams, employees, services,\ncustomers, incidents, decisions, ...
    SEED->>GS: build_graph()\n85 nodes, 260 edges
    GS-->>SEED: GraphStore ready
    RELDB-->>SEED: records stored

    MAIN->>INGEST: DocumentIngestService.run()
    INGEST->>RELDB: check which docs already indexed
    loop for each un-indexed document
        INGEST->>INGEST: parse → chunk (300 tokens, 50 overlap)
        INGEST->>VS: embed + upsert chunk vector
        INGEST->>RELDB: update document status = "indexed"
    end
    VS-->>INGEST: 70 chunks stored
    INGEST-->>MAIN: done

    MAIN-->>CLI: app READY (:8001)
```

### Document ingest pipeline — component wiring

```mermaid
flowchart TD
    subgraph input ["Input"]
        FILE["sample_data/documents/*.md\n(15 documents)"]
    end

    subgraph parser ["rag/ingest.py — Parse Stage"]
        PARSE_MD["parse_markdown(file_path)\n→ raw text string"]
        PARSE_PDF["parse_pdf(file_path)\n→ raw text string (Phase 6)"]
        PARSE_TXT["parse_txt(file_path)\n→ raw text string"]
    end

    subgraph chunker ["rag/ingest.py — Chunk Stage"]
        CHUNK["RecursiveTextSplitter\nchunk_size=300 tokens\noverlap=50 tokens\n→ list of Chunk objects\neach with: text, doc_id, position"]
    end

    subgraph safety ["backend/app/core/guardrails.py — Safety Stage"]
        SCAN["scan_for_injection(chunk.text)\n• regex patterns\n• keyword blocklist\n→ safe | flagged | blocked"]
        FLAG["flagged chunks stored with\ninjection_detected=True\nnot blocked from index\nbut never executed as instructions"]
    end

    subgraph embed ["rag/ingest.py — Embed Stage"]
        EMBED_MODEL["get_embedding_model()\n(fake embedder in offline mode)\n→ vector[1536 floats]"]
    end

    subgraph store ["Storage"]
        VS["VectorStore.upsert(\n  id=chunk_id,\n  vector=vector,\n  metadata={doc_id, position, text}\n)"]
        RELDB["DocumentRepository.update_status(\n  doc_id, status='indexed',\n  chunk_count=N\n)"]
    end

    FILE --> PARSE_MD & PARSE_TXT & PARSE_PDF
    PARSE_MD & PARSE_TXT & PARSE_PDF --> CHUNK
    CHUNK --> SCAN
    SCAN -->|"safe"| EMBED_MODEL
    SCAN -->|"flagged"| FLAG
    FLAG --> EMBED_MODEL
    EMBED_MODEL --> VS
    VS --> RELDB
```

### Store address book — where each type of data lives

```mermaid
graph TB
    subgraph stores_phase2 ["All stores at end of Phase 2"]
        subgraph reldb ["Relational DB (SQLite file)"]
            RS["research_sessions\n(empty until first question)"]
            DOC["documents\n(15 rows — one per file)"]
            GN["graph_nodes\n(85 rows — entities)"]
            GE["graph_edges\n(260 rows — relationships)"]
            AL["audit_logs\n(empty until first action)"]
        end

        subgraph vectordb ["Vector Store (in-memory dict)"]
            VS["70 chunk embeddings\neach: {id, vector[1536], metadata}"]
        end

        subgraph graphdb ["Graph Store (in-memory dict)"]
            GDB["85 nodes\n• 6 teams\n• 20 employees\n• 8 services\n• 10 customers\n• 12 incidents\n• etc.\n260 edges\n• OWNS, IMPACTED,\n  LED_TO, WORKS_FOR, ..."]
        end

        subgraph cache ["Cache (fakeredis in-process)"]
            CACHE["Empty at start\npopulated on first queries"]
        end
    end
```

### How test infrastructure maps to Phase 2 stores

```mermaid
flowchart LR
    subgraph prod ["Production stores"]
        PG["PostgreSQL\n(DATABASE_URL=postgresql://...)"]
        QD["Qdrant\n(VECTOR_STORE=qdrant)"]
        N4["Neo4j\n(GRAPH_STORE=neo4j)"]
        RD["Redis\n(REDIS_URL=redis://...)"]
    end

    subgraph test ["Test / offline stores (conftest.py)"]
        SQ["SQLite\n(in-memory or /tmp/test.db)"]
        MV["MemoryVectorStore\n(Python dict)"]
        MG["MemoryGraphStore\n(Python dict)"]
        FR["fakeredis\n(in-process)"]
    end

    PG -.->|"replaced by"| SQ
    QD -.->|"replaced by"| MV
    N4 -.->|"replaced by"| MG
    RD -.->|"replaced by"| FR
```

---

## Networking Summary for Phase 2

| Component | Phase 2 adapter | Protocol | Port | Notes |
|-----------|----------------|----------|------|-------|
| FastAPI backend | — | HTTP | 8001 | Unchanged from Phase 1 |
| Relational DB | SQLite | File I/O | n/a | `data/enterprise.db` on disk |
| Vector store | MemoryVectorStore | In-process | n/a | Python dict, wiped on restart |
| Graph store | MemoryGraphStore | In-process | n/a | Rebuilt from JSON each startup |
| Cache | fakeredis | In-process | n/a | No network — Python object |
| Document files | — | File I/O | n/a | `sample_data/documents/` |

> **Still no Docker in Phase 2.** All four stores remain inside the Python process.
> Phase 14 introduces Docker Compose and maps production adapters to their standard ports:
> PostgreSQL → 5432, Qdrant → 6333, Neo4j → 7687 (Bolt) / 7474 (HTTP), Redis → 6379.

---

## Complete Component Wiring at End of Phase 2

```mermaid
graph TB
    subgraph entry ["Entry Points"]
        UV["uvicorn\nmake backend"]
        PT["pytest\nmake test"]
        DEMO["python scripts/demo.py\nmake demo"]
        SEED_CMD["make seed-graph"]
        INGEST_CMD["make ingest"]
    end

    subgraph app ["FastAPI Application (:8001)"]
        subgraph mw ["Middleware"]
            RCM["RequestContextMiddleware\nX-Request-ID"]
        end
        subgraph routers ["Routers"]
            HR["/health/live\n/health/ready"]
        end
        subgraph lifecycle ["Lifespan"]
            LIFE["startup:\n1. create_tables()\n2. SeedService.run()\n3. DocumentIngestService.run()"]
        end
    end

    subgraph data_layer ["Data Layer"]
        subgraph repos ["Repositories"]
            RREPO["ResearchRepository"]
            DREPO["DocumentRepository"]
            GREPO["GraphRepository"]
            AREPO["AuditRepository"]
        end
        subgraph stores ["Stores"]
            RELDB["SQLite / PostgreSQL"]
            VS["VectorStore (memory/Qdrant)"]
            GS["GraphStore (memory/Neo4j)"]
            CACHE["Redis / fakeredis"]
        end
    end

    subgraph core ["backend/app/core/"]
        CFG["config.py"]
        LOG["logging.py"]
        DB["db.py"]
    end

    UV & DEMO --> app
    PT --> app
    SEED_CMD --> LIFE
    INGEST_CMD --> LIFE

    app --> CFG & LOG
    LIFE --> DB
    DB --> RELDB

    LIFE -->|"seed"| RREPO & DREPO & GREPO & AREPO
    RREPO & DREPO & GREPO & AREPO --> RELDB
    LIFE -->|"ingest"| VS & GS

    app -.->|"Phase 3+"| SERVICES["services/"]
    app -.->|"Phase 10+"| AGENTS["agents/"]
    app -.->|"Phase 6+"| RAG["rag/"]
```

---

## Key Infra Principles Set in Phase 2

```mermaid
mindmap
  root((Phase 2 Infra Principles))
    Single DB session per request
      AsyncSession injected by FastAPI DI
      Commits on success, rolls back on error
      Never shared across requests
    Four-store architecture
      Relational for structured records
      Vector for semantic search
      Graph for relationship traversal
      Cache for speed
    Offline-first stores
      All four stores have in-process adapters
      make test needs zero network calls
      Adapters swapped via config not code
    Idempotent startup
      Seed skipped if data already present
      Ingest skipped for already-indexed docs
      Safe to restart without data loss
    Security at ingest time
      Prompt injection detected during chunking
      Not at query time when too late
```
