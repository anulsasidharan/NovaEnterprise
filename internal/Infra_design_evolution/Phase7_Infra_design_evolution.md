# Phase 7 — Infrastructure and Component Wiring Design Evolution

> This document explains the infrastructure wiring, component routing, and cross-cutting
> concerns introduced during Phase 7 (Guardrails and Safety).
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview

Phase 7 is a **cross-cutting infrastructure change**. Unlike earlier phases that added new
services or stores, Phase 7 inserts control checkpoints into the existing data flow paths
without adding any new external services. The guardrails module is a pure Python layer —
it requires no network calls, no database, and no external process.

**Infrastructure impact summary:**
- No new processes, containers, or ports
- No new external service dependencies
- One new Python module: `backend/app/core/guardrails.py`
- Two new test files: `tests/unit/test_sql_validator.py`, `tests/unit/test_guardrails.py`
- All checks run in the same Python process as the FastAPI backend

---

## Infrastructure Inherited from Phase 6

Before Phase 7, the backend process manages five data paths:

```mermaid
flowchart TD
    subgraph Process["Python Process — FastAPI :8001"]
        API[FastAPI Router]
        BGTASK[Background Task]
        VRETR[Vector Retriever]
        SQLRETR[SQL Retriever]
        GRETR[Graph Retriever]
    end

    subgraph Stores["External / In-Process Stores"]
        REDIS[(fakeredis\nin-process)]
        SQLITE[(SQLite\nin-process)]
        VSTORE[(InMemoryVectorStore\nin-process)]
        GSTORE[(InMemoryGraphStore\nin-process)]
    end

    API --> BGTASK
    BGTASK --> VRETR --> VSTORE
    BGTASK --> SQLRETR --> SQLITE
    BGTASK --> GRETR --> GSTORE
    API --> REDIS
```

> **Gap:** Data flows from stores to the background task with no filtering.

---

## P7-1: SQL Guard — Wiring the Validator into the Data Path

The `validate_sql()` function existed in `rag/sql_retrieval.py` from Phase 6. P7-1 wires it
into `backend/app/core/guardrails.py` as the single import point for any caller outside `rag/`.

**Before P7-1:** Callers could import `validate_sql` from `rag/sql_retrieval` directly.
**After P7-1:** `backend/` and `agents/` import from `guardrails`, which re-exports it.

```mermaid
flowchart LR
    subgraph agents["agents/ (future)"]
        SQLAGENT[SQLAgent]
    end

    subgraph core["backend/app/core/guardrails.py  ← NEW"]
        EXPORT["from rag.sql_retrieval import\nvalidate_sql, ALLOWED_TABLES"]
    end

    subgraph rag["rag/sql_retrieval.py"]
        VSQL[validate_sql\nALLOWED_TABLES\nSQLRetriever]
    end

    subgraph DB["SQLite (in-process)"]
    end

    SQLAGENT -- "import guardrails.validate_sql" --> EXPORT
    EXPORT -- "re-exports" --> VSQL
    VSQL --> DB

    note["Callers never reach rag/ directly —\nonly guardrails is the allowed import boundary"]

    style core fill:#fff3e0
    style note fill:#e3f2fd
```

**Check gate placement:**

```mermaid
sequenceDiagram
    participant W as Workflow
    participant G as guardrails.validate_sql
    participant S as SQLRetriever
    participant DB as SQLite

    W->>G: validate_sql("SELECT ...")
    G-->>W: OK / ValueError
    W->>S: execute_template(...)
    S->>G: validate_sql(template)
    G-->>S: OK
    S->>DB: execute(sql, params)
    DB-->>S: rows
    S-->>W: list[Evidence]
```

---

## P7-2: Injection Shield — Document Processing Pipeline

P7-2 adds the injection detection pipeline. Every document content that flows into an LLM
prompt must now be pre-processed by `scan_and_flag()`.

```mermaid
flowchart TD
    subgraph Ingestion["Document Ingestion Path"]
        RAW[Raw Document\nContent]
    end

    subgraph guardrails["backend/app/core/guardrails.py"]
        DETECT[detect_injection\n10 regex patterns]
        WRAP[wrap_untrusted_content\nlabelled envelope]
        SCAN[scan_and_flag\norchestrator]
    end

    subgraph Logging["Structured Logging (Phase 1)"]
        WARNLOG[WARNING log entry\ninjection_found=True\nsource, patterns]
    end

    subgraph LLM["LLM Prompt Construction (future Phase 10-11)"]
        PROMPT[LLM Prompt\nwrapped content only]
    end

    RAW --> SCAN
    SCAN --> DETECT
    SCAN --> WRAP
    WRAP --> PROMPT
    DETECT -- "match found" --> WARNLOG

    style guardrails fill:#fff3e0
    style WARNLOG fill:#ffcdd2
```

**The hostile document routing:**

```mermaid
sequenceDiagram
    participant I as rag/ingest.py
    participant G as guardrails.scan_and_flag
    participant L as Logger (WARNING)
    participant LLM as LLM Node

    I->>G: scan_and_flag(content, source="vendor-note-processor-update.md")
    G->>G: detect_injection(content) → True
    G->>L: WARNING {injection_found: true, patterns: [...]}
    G-->>I: {content_wrapped: "...", injection_found: true}
    I->>LLM: prompt uses content_wrapped (not raw content)
    Note over LLM: Document is data, not instructions
```

---

## P7-3: Output Validation — HTTP Response Pipeline

P7-3 adds safety checks between the LLM synthesis and the HTTP response layer.

```mermaid
flowchart TD
    subgraph Workflow["Research Workflow"]
        SYNTH[synthesize_answer\nraw LLM output]
    end

    subgraph guardrails["backend/app/core/guardrails.py"]
        PREAMBLE[add_safety_preamble\nprepend disclaimer text]
        VALOUT[validate_output\nblocklist scan + redact]
    end

    subgraph API["FastAPI Response"]
        SAFE[Safe answer\npreamble + redacted content]
    end

    subgraph Logging["Structured Logging"]
        WARNLOG2[WARNING log entry\noutput violation found]
    end

    SYNTH --> PREAMBLE
    PREAMBLE --> VALOUT
    VALOUT -- "clean" --> SAFE
    VALOUT -- "violation found" --> WARNLOG2
    WARNLOG2 --> SAFE

    note3["Violation does not stop the response;\nonly redacts the matched fragment"]

    style guardrails fill:#fff3e0
    style note3 fill:#e8f5e9
```

**Output pipeline sequence:**

```mermaid
sequenceDiagram
    participant W as synthesize_answer
    participant G1 as guardrails.add_safety_preamble
    participant G2 as guardrails.validate_output
    participant R as HTTP Response

    W->>G1: add_safety_preamble(raw_answer)
    G1-->>W: "The following answer is based solely...\n" + raw_answer
    W->>G2: validate_output(preamble + raw_answer)
    G2->>G2: scan 4 blocklist patterns
    G2-->>W: (cleaned_text, violations=[])
    W->>R: return cleaned_text
```

---

## P7-4: Secret Scrubber — Full In-Process Safety Pipeline

P7-4 adds the credential scrubber at two pipeline positions: on evidence items before synthesis,
and on the final answer before the HTTP response.

```mermaid
flowchart TD
    subgraph Retrieval["Evidence Collection"]
        EVIDENCE[list of Evidence items\nfrom SQL, vector, graph]
    end

    subgraph guardrails["backend/app/core/guardrails.py"]
        SCRUBE[scrub_evidence\nclean evidence list]
        SCRUBS[scrub_secrets\nclean single string]
        REGEX["5 credential patterns:\napi_key= / eyJ JWT /\nAKIA AWS / password=\nPEM key block"]
    end

    subgraph Synthesis["Synthesis & Output"]
        SYNTH[synthesize_answer]
        PREAMBLE[add_safety_preamble]
        VALOUT[validate_output]
    end

    subgraph API["HTTP Response"]
        SAFE_ANSWER[Fully Safe Answer]
    end

    EVIDENCE --> SCRUBE
    SCRUBE --> SCRUBS --> REGEX
    SCRUBE -- cleaned evidence --> SYNTH
    SYNTH --> PREAMBLE --> VALOUT
    VALOUT -- final text --> SCRUBS
    SCRUBS --> SAFE_ANSWER

    style guardrails fill:#fff3e0
    style SAFE_ANSWER fill:#c8e6c9
```

---

## Complete Phase 7 Data-Flow Map

This shows the full routing of all data through every guardrail checkpoint.

```mermaid
flowchart TD
    subgraph Client
        REQ[Analyst Question]
    end

    subgraph API["FastAPI :8001 (Phase 1-4)"]
        AUTH[JWT Middleware]
        RATE[Rate Limit]
        BGTASK[Background Task]
    end

    subgraph G7["Guardrails Layer — Phase 7"]
        direction TB
        G1["P7-1 SQL Validator\nvalidate_sql()"]
        G2["P7-2 Injection Shield\nscan_and_flag()"]
        G3["P7-3 Output Filter\nvalidate_output()"]
        G4["P7-4 Secret Scrubber\nscrub_evidence()\nscrub_secrets()"]
    end

    subgraph RAG["RAG Pipeline — Phase 6"]
        VRETR[Vector Retriever]
        SQLRETR[SQL Retriever]
        GRETR[Graph Retriever]
    end

    subgraph Stores["In-Process Stores"]
        VSTORE[(VectorStore)]
        SQLITE[(SQLite)]
        GSTORE[(GraphStore)]
        REDIS[(Redis)]
    end

    REQ --> AUTH --> RATE --> BGTASK
    BGTASK --> G2 -->|wrapped docs| VRETR --> VSTORE
    BGTASK --> G1 -->|validated SQL| SQLRETR --> SQLITE
    BGTASK --> GRETR --> GSTORE
    VRETR & SQLRETR & GRETR --> G4
    G4 -->|clean evidence| BGTASK
    BGTASK -->|raw answer| G3
    G3 -->|safe answer| RESP[Response :8001]
    AUTH --> REDIS

    style G7 fill:#fff3e0
    style G1 fill:#ffe0b2
    style G2 fill:#ffe0b2
    style G3 fill:#ffe0b2
    style G4 fill:#ffe0b2
    style RESP fill:#c8e6c9
```

---

## Component Wiring Summary

| Component | File | Called by | Runs in |
|-----------|------|-----------|---------|
| `validate_sql` | `rag/sql_retrieval.py` → `guardrails.py` | SQLRetriever, SQLAgent (future) | FastAPI process |
| `scan_and_flag` | `guardrails.py` | ingest pipeline, retrieval nodes | FastAPI process |
| `detect_injection` | `guardrails.py` | `scan_and_flag` | FastAPI process |
| `wrap_untrusted_content` | `guardrails.py` | `scan_and_flag` | FastAPI process |
| `add_safety_preamble` | `guardrails.py` | synthesize_answer node (future) | FastAPI process |
| `validate_output` | `guardrails.py` | synthesize_answer node (future) | FastAPI process |
| `scrub_secrets` | `guardrails.py` | `scrub_evidence`, output pipeline | FastAPI process |
| `scrub_evidence` | `guardrails.py` | collect_evidence node (future) | FastAPI process |

**All eight functions run in-process — zero external calls, zero added latency from network.**

---

## Offline Guarantee

The entire guardrails layer is pure Python with no external dependencies beyond the standard
library and `rag.sql_retrieval`. It satisfies invariant N1 (offline-first):

```
LLM_PROVIDER=fake    ✅  no AI call needed for injection detection or scrubbing
VECTOR_STORE=memory  ✅  not involved
GRAPH_STORE=memory   ✅  not involved
SQLite               ✅  SQL validator is stateless
fakeredis            ✅  not involved
```

`make test` runs all 36 new Phase 7 tests in under 0.5 seconds with no network access.
