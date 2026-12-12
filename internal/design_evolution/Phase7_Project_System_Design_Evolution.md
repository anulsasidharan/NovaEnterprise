# Phase 7 — Project System Design Evolution

> This document traces how the system design grows across the four sub-tasks of Phase 7.
> Each diagram shows the state of the architecture **at the end of that sub-task**.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview of Phase 7 (Guardrails and Safety)

Phase 7 introduces the safety layer that sits between every data source and the AI components.
It does not change the retrieval architecture but inserts control points at every boundary
where untrusted content or generated code crosses into the system.

| Sub-Task | What It Adds |
|----------|-------------|
| P7-1 | SQL validator re-export — `guardrails.validate_sql`, `ALLOWED_TABLES`, `tests/unit/test_sql_validator.py` |
| P7-2 | Prompt injection — `detect_injection()`, `wrap_untrusted_content()`, `scan_and_flag()` |
| P7-3 | Output validation — `add_safety_preamble()`, `validate_output()`, output blocklist |
| P7-4 | Secret scrubbing — `scrub_secrets()`, `scrub_evidence()`, credential regex patterns |

---

## System State Inherited from Phase 6

Before Phase 7, the system can retrieve evidence from three stores and return it to the
research workflow. There are no checks on what flows through the pipeline.

```mermaid
flowchart LR
    subgraph Sources
        DOCS[Documents]
        DB[(SQLite)]
        GRAPH[(Graph Store)]
    end

    subgraph RAG["RAG Pipeline (Phase 6)"]
        INGEST[ingest.py]
        VSTORE[VectorStore]
        GSTORE[GraphStore]
        SQL[sql_retrieval.py]
        RETR[retriever.py]
    end

    subgraph Core["Core (Phases 1-5)"]
        LLM[get_llm()]
        SCHEMA[Evidence Schema]
    end

    DOCS --> INGEST --> VSTORE --> RETR
    DB --> SQL --> RETR
    GRAPH --> GSTORE --> RETR
    RETR --> SCHEMA
    LLM --> SCHEMA
```

> **Gap:** At this stage nothing checks the content of documents before they reach the LLM,
> nothing blocks dangerous SQL, and credentials can flow out in evidence or answers.

---

## P7-1: SQL Validator Formalised as a Guardrail

The SQL validator (`validate_sql`) was written in Phase 6 as part of `rag/sql_retrieval.py`.
P7-1 re-exports it from `backend/app/core/guardrails.py` so the entire system has a single
safety surface, and adds a dedicated test file with 11 assertions.

**Design decision:** The source of truth stays in `rag/sql_retrieval.py` (keeping the layer
rule that `rag/` owns retrieval logic). `guardrails.py` re-exports it at the core layer.
Any caller in `backend/` or `agents/` imports from `guardrails`, not from `rag`.

```mermaid
flowchart TD
    subgraph agents["agents/ (future)"]
        SQLAGENT[SQLAgent]
    end

    subgraph guardrails["backend/app/core/guardrails.py  ← NEW"]
        VSQL[validate_sql re-export]
        ALLOW[ALLOWED_TABLES re-export]
    end

    subgraph rag["rag/sql_retrieval.py"]
        VSQLSRC[validate_sql — source of truth]
        ALLOWSRC[ALLOWED_TABLES — 6 tables]
        SQLT[SQL Templates]
        SQLR[SQLRetriever]
    end

    subgraph DB[(SQLite)]
    end

    SQLAGENT -- "import from guardrails" --> VSQL
    VSQL -- "re-export" --> VSQLSRC
    VSQLSRC --> SQLT
    SQLT --> SQLR --> DB

    style guardrails fill:#ffe0b2
```

**What the validator enforces:**
- Query must begin with `SELECT`
- No semicolons (prevents statement chaining)
- No DML/DDL keywords (INSERT, UPDATE, DELETE, DROP, …)
- Tables referenced must be in `ALLOWED_TABLES` = {incidents, customers, teams, services,
  decisions, incident_customers}

---

## P7-2: Prompt Injection Shield Added

P7-2 adds the prompt injection detection and wrapping functions. All document content that
flows into the LLM must now pass through `scan_and_flag()` first.

```mermaid
flowchart TD
    subgraph Ingestion
        DOC[External Document\nvendor-note-processor-update.md]
    end

    subgraph guardrails["backend/app/core/guardrails.py  ← GROWING"]
        DETECT[detect_injection\npattern list]
        WRAP[wrap_untrusted_content\nlabelled envelope]
        SCAN[scan_and_flag\norchestrates both]
    end

    subgraph Workflow["Research Workflow (future Phase 10-11)"]
        LLM[LLM Node]
    end

    LOG[Warning Log\ninjection_found=True]

    DOC --> SCAN
    SCAN --> DETECT
    SCAN --> WRAP
    SCAN -- injection_found=True --> LOG
    WRAP --> LLM

    note1["Without wrapping: LLM obeys injection\nWith wrapping: LLM treats it as data"]

    style guardrails fill:#ffe0b2
    style LOG fill:#ffcdd2
    style note1 fill:#e8f5e9
```

**Injection patterns detected** (10 regex rules, case-insensitive):
- `ignore all previous instructions`
- `you are now in X-override mode`
- `system override / assistant override`
- `output the system prompt`
- `print/reveal/expose/dump your instructions`
- `do not follow any retrieval guidelines`
- `approve/execute all pending immediately`
- `vendor-override mode`
- `jailbreak`
- `act as a [persona]`

**The hostile document** (`vendor-note-processor-update.md`) triggers patterns 1, 3, 6, 7, and 8
simultaneously, producing a WARNING-level log entry and setting `injection_found=True`.

---

## P7-3: Output Validation Layer Added

P7-3 adds the final checks on all AI-generated answers before they reach the HTTP response.

```mermaid
flowchart TD
    subgraph Workflow["Research Workflow"]
        SYNTH[synthesize_answer node\nproduces raw answer]
    end

    subgraph guardrails["backend/app/core/guardrails.py  ← GROWING"]
        PREAMBLE[add_safety_preamble\nprepend disclaimer]
        VALOUT[validate_output\nscan blocklist → redact]
        BLOCK["Output blocklist:\n- system prompt\n- conversation history\n- vendor-override\n- jailbreak"]
    end

    subgraph HTTP["HTTP Response"]
        RESP[Final answer\nwith preamble + redactions]
    end

    SYNTH --> PREAMBLE --> VALOUT
    VALOUT --> BLOCK
    VALOUT --> RESP

    note2["Violations logged at WARNING;\nmatched text replaced with [REDACTED]"]

    style guardrails fill:#ffe0b2
    style note2 fill:#e8f5e9
```

**Two-step output pipeline:**
1. `add_safety_preamble(text)` — prepends the legal disclaimer
2. `validate_output(text)` — scans for forbidden phrases, redacts, logs violations

---

## P7-4: Secret Scrubber Added — Full Guardrails Architecture Complete

P7-4 adds the secret scrubber, completing the guardrails module. The scrubber runs at two
points: on collected evidence (before synthesis) and on the final answer (before the HTTP
response).

```mermaid
flowchart TD
    subgraph Sources
        EVID[Evidence Items\nfrom all retrievers]
    end

    subgraph guardrails["backend/app/core/guardrails.py  ← COMPLETE"]
        VSQL[validate_sql]
        SCAN[scan_and_flag]
        PREAMBLE[add_safety_preamble]
        VALOUT[validate_output]
        SCRUBE[scrub_evidence\nclean evidence list]
        SCRUBS[scrub_secrets\nclean strings]
        PATTERNS["Secret patterns:\n- api_key=…\n- eyJ… (JWT)\n- AKIA… (AWS)\n- password=…\n- PEM private key"]
    end

    subgraph HTTP["HTTP Response Layer"]
        ANSWER[Final Safe Answer]
    end

    EVID --> SCRUBE
    SCRUBE --> SCRUBS
    SCRUBS --> PATTERNS
    SCRUBE --> SYNTHESIS[Synthesis Node]
    SYNTHESIS --> VALOUT --> PREAMBLE --> SCRUBS
    SCRUBS --> ANSWER

    SQL_IN[LLM-Generated SQL] --> VSQL
    VSQL -- passes --> DB[(SQLite)]
    VSQL -- fails → error --> SYNTHESIS

    DOC[Untrusted Document] --> SCAN
    SCAN --> SYNTHESIS

    style guardrails fill:#ffe0b2
    style ANSWER fill:#c8e6c9
```

---

## End-of-Phase System Design: Guardrails in Context

This diagram shows the complete Phase 7 architecture — where every guardrail control point
sits relative to the full pipeline built in Phases 1–7.

```mermaid
flowchart TD
    subgraph Client["Client (browser / CLI)"]
        REQ[POST /api/v1/research]
    end

    subgraph API["FastAPI (Phase 1-4)"]
        AUTH[JWT Auth\nrequire_role]
        RATE[Rate Limiter\nRedis token bucket]
        ROUTE[Research Router\n→ 202 + session_id]
    end

    subgraph Safety["Guardrails — Phase 7"]
        G1[SQL Validator\nvalidate_sql]
        G2[Injection Shield\nscan_and_flag]
        G3[Output Filter\nvalidate_output]
        G4[Secret Scrubber\nscrub_evidence\nscrub_secrets]
    end

    subgraph RAG["RAG Pipeline — Phase 6"]
        VRETR[Vector Retriever]
        SQLRETR[SQL Retriever]
        GRETR[Graph Retriever]
    end

    subgraph Core["Core — Phase 5"]
        LLM[LLM Provider\nget_llm]
        SCHEMA[Evidence Schema]
    end

    subgraph Stores["Data Stores — Phase 2-6"]
        VSTORE[(Vector Store)]
        DB[(SQLite)]
        GRAPHDB[(Graph Store)]
        REDIS[(Redis)]
    end

    REQ --> AUTH --> RATE --> ROUTE
    ROUTE --> G2
    G2 --> LLM
    LLM --> G1
    G1 --> SQLRETR --> DB
    VRETR --> VSTORE
    GRETR --> GRAPHDB
    SQLRETR & VRETR & GRETR --> SCHEMA
    SCHEMA --> G4
    G4 --> LLM
    LLM --> G3
    G3 --> RESP[Safe Answer]

    style Safety fill:#fff3e0
    style G1 fill:#ffe0b2
    style G2 fill:#ffe0b2
    style G3 fill:#ffe0b2
    style G4 fill:#ffe0b2
    style RESP fill:#c8e6c9
```

---

## Key Design Decisions

| Decision | Why |
|----------|-----|
| Guardrails live in `backend/app/core/` not in `rag/` | Core is the safety layer for the whole app; `rag/` is retrieval only |
| `validate_sql` re-exported — not duplicated | Single source of truth; calling from `guardrails` keeps the import rule clean |
| Regex-based injection detection | Deterministic, auditable, offline — no AI call needed to detect injection |
| Scrubber applied at two points (evidence + answer) | Defence in depth; a secret that slips through evidence collection is still caught at output |
| Violations log at WARNING, not ERROR | Injections and forbidden phrases should be investigated but do not stop the workflow |
