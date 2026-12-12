# Phase 11 — Project System Design Evolution

> This document traces how the system design grows across the four sub-tasks of Phase 11.
> Each diagram shows the state of the architecture **at the end of that sub-task**.

---

## Overview of Phase 11 (Graph Orchestration and Research Service)

Phase 11 is the first phase where a real research answer is produced end-to-end.
It wires all 10 workflow nodes (Phase 10) into a running LangGraph graph,
attaches an observability tracer, and connects the graph to a research session
service that the FastAPI layer calls as a background task.

| Sub-Task | Component | Key Output |
|----------|-----------|-----------|
| P11-1 | agents/checkpointer.py | InMemoryCheckpointer, get_checkpointer() |
| P11-2 | agents/graph.py | GRAPH_NODES, GRAPH_EDGES, build_graph() |
| P11-3 | backend/app/core/observability.py | WorkflowTracer, WorkflowEvent |
| P11-4 | backend/app/services/research_service.py | ResearchService, 202 polling contract live |

---

## System State Inherited from Phase 10

After Phase 10, all 10 nodes exist as standalone functions.  There is no
graph connecting them and no way to run a research session end-to-end.

```mermaid
flowchart LR
    subgraph Nodes["10 Workflow Nodes (Phase 10)"]
        AQ["analyze_query"]
        AC["assess_complexity"]
        DEC["decompose"]
        RR["route_retrieval"]
        CE["collect_evidence"]
        CME["check_missing_evidence"]
        CR["corrective_retrieval"]
        VE["verify_evidence"]
        SA["synthesize_answer"]
        VC["verify_citations"]
    end

    subgraph Gap["Missing (Phase 11 will add)"]
        G1["Graph wiring"]
        G2["Checkpointer"]
        G3["Tracer"]
        G4["Research Service"]
    end

    style Gap fill:#fff9c4
```

The API's `POST /api/v1/research` exists (Phase 4) but runs a stub function
that returns a placeholder answer.

---

## P11-1: ResearchState Checkpointer Added

The `InMemoryCheckpointer` stores state snapshots keyed by `thread_id`.
LangGraph's `graph.invoke()` will use this to persist intermediate state.

```mermaid
flowchart TD
    subgraph New_P11_1["agents/checkpointer.py ← NEW P11-1"]
        IMC["InMemoryCheckpointer\n_store: dict[thread_id → list[entry]]"]
        PUT["put(config, checkpoint)"]
        GET["get(config) → latest entry | None"]
        LIST["list(config) → newest-first iterator"]
        SING["get_checkpointer() → singleton"]
    end

    subgraph ResState["backend/app/schemas/common.py (Phase 5)"]
        RS["ResearchState\n(TypedDict — already exists)"]
    end

    IMC --> PUT & GET & LIST
    SING --> IMC
    RS -. "state shape\ncheckpointed" .-> IMC

    style New_P11_1 fill:#e8f5e9
```

**Key design choice:** The checkpointer is an in-memory dict (not SQLite or Postgres)
so the system stays fully offline for `make test` and `make demo`.

---

## P11-2: Graph Wiring — Full 10-Node Pipeline

`agents/graph.py` connects all 10 nodes with LangGraph's `StateGraph`.
The only conditional edge is after `check_missing_evidence`.

```mermaid
flowchart TD
    subgraph Graph["agents/graph.py ← NEW P11-2"]
        AQ[analyze_query]
        AC[assess_complexity]
        DEC[decompose]
        RR[route_retrieval]
        CE[collect_evidence]
        CME[check_missing_evidence]
        CR[corrective_retrieval]
        VE[verify_evidence]
        SA[synthesize_answer]
        VC[verify_citations]
        DONE([END])

        AQ --> AC --> DEC --> RR --> CE --> CME
        CME -->|"unanswered AND rounds < MAX"| CR
        CME -->|"all answered OR max rounds"| VE
        CR --> VE
        VE --> SA --> VC --> DONE
    end

    subgraph Exports["Exported names"]
        GN["GRAPH_NODES: list[str]\n(source of truth)"]
        GE["GRAPH_EDGES: list[tuple]\n(deterministic edges)"]
        BG["build_graph(tracer?) → CompiledGraph"]
    end

    style Graph fill:#e8f5e9
    style Exports fill:#e3f2fd
```

**GRAPH_NODES is the single source of truth** — it lists all 10 node names.
Any code that needs to iterate over the workflow nodes reads this list.

---

## P11-3: Observability Tracer Added

The `WorkflowTracer` wraps each node with a context manager that records
start time, end time, duration, and any error.

```mermaid
flowchart TD
    subgraph Obs["backend/app/core/observability.py ← NEW P11-3"]
        WT["WorkflowTracer\nsession_id\n_events: list[WorkflowEvent]"]
        WE["WorkflowEvent\n• id (evt-xxxxxxxx)\n• node_name\n• started_at / completed_at\n• duration_ms\n• error | None"]
        NM["tracer.node(name) — context manager\nrecords timing, re-raises errors"]
        FE["tracer.flush_events() → list[WorkflowEvent]"]
    end

    subgraph GraphWrap["Graph node wrapping (build_graph)"]
        ORIG["original node function(state)"]
        WRAP["_wrap(name, fn)\n→ with tracer.node(name): fn(state)"]
    end

    WT --> NM & FE
    NM --> WE
    ORIG --> WRAP
    WRAP --> WT

    style Obs fill:#e8f5e9
    style GraphWrap fill:#fff3e0
```

**Events are batched:** The tracer collects events in its internal list during
`graph.invoke()`, then `flush_events()` returns them all in one shot after
the graph finishes.  This avoids any locking or concurrent-write issues.

---

## P11-4: Research Service + API Wired — Full End-to-End

`ResearchService` owns session lifecycle.  The API calls it and schedules
the workflow as a FastAPI `BackgroundTask`.

```mermaid
flowchart TD
    subgraph Client["HTTP Client (browser / test)"]
        C1["POST /api/v1/research\n{question}"]
        C2["GET /api/v1/research/{id}\nevery 2 s"]
        C3["GET /api/v1/research/{id}/events"]
    end

    subgraph API["backend/app/api/research.py ← UPDATED P11-4"]
        R1["create_research_session\n→ 202 {session_id, status:'pending'}"]
        R2["get_research_session\n→ ResearchSessionOut"]
        R3["get_session_events\n→ WorkflowEventsOut"]
    end

    subgraph Svc["backend/app/services/research_service.py ← NEW P11-4"]
        CS["create_session(question, user_id)\n→ session_id"]
        RW["run_workflow(session_id, question)\n(called as BackgroundTask)"]
        GP["get_session / list_sessions\nget_events"]
    end

    subgraph BG["Background Task (runs AFTER 202 sent)"]
        S1["status = 'running'"]
        S2["tracer = WorkflowTracer(session_id)"]
        S3["graph = build_graph(tracer)"]
        S4["graph.invoke(initial_state)"]
        S5["_persist_events(tracer.flush_events())"]
        S6["status = 'completed' | 'failed'"]
    end

    subgraph Store["In-Memory Store"]
        SS["_sessions: dict[id → ResearchSessionOut]"]
        SE["_events:   dict[id → list[WorkflowEventOut]]"]
    end

    C1 --> R1 --> CS
    CS --> SS
    R1 -->|"202 immediately"| Client
    R1 -->|"add_task"| RW
    RW --> S1 --> S2 --> S3 --> S4 --> S5 --> S6
    S6 --> SS & SE
    C2 --> R2 --> GP --> SS
    C3 --> R3 --> GP --> SE

    style BG fill:#e8f5e9
    style Svc fill:#e8f5e9
    style Store fill:#e3f2fd
```

---

## Final Phase 11 Architecture

The complete picture after all four sub-tasks:

```mermaid
flowchart LR
    subgraph HTTP["HTTP Layer"]
        API["FastAPI\nbackend/app/api/research.py"]
    end

    subgraph Service["Service Layer"]
        RS["ResearchService\nbackend/app/services/research_service.py"]
    end

    subgraph Workflow["Workflow Layer"]
        GRAPH["LangGraph Graph\nagents/graph.py"]
        TRACER["WorkflowTracer\nobservability.py"]
        CHKPT["InMemoryCheckpointer\nagents/checkpointer.py"]
    end

    subgraph Nodes["10 Workflow Nodes\nagents/nodes/"]
        N1["analyze_query"]
        N2["assess_complexity"]
        N3["...8 more nodes..."]
    end

    subgraph Stores["In-Memory Stores"]
        SS["_sessions"]
        SE["_events"]
        SC["_store (checkpoints)"]
    end

    API -->|"create_session()"| RS
    API -->|"BackgroundTask"| RS
    RS -->|"build_graph(tracer)"| GRAPH
    RS -->|"new WorkflowTracer"| TRACER
    GRAPH -->|"graph.invoke(state)"| Nodes
    TRACER -->|"wraps each node"| Nodes
    GRAPH -->|"checkpoint after each step"| CHKPT
    RS --> SS & SE
    CHKPT --> SC
```

---

## What Changes Between Phases

| Aspect | Before Phase 11 | After Phase 11 |
|--------|-----------------|----------------|
| `POST /api/v1/research` | Returns stub answer | Returns real 202 + starts workflow |
| Workflow | Placeholder `_simulate_workflow` | Full 10-node LangGraph graph |
| Events | Hardcoded list of 11 fake events | Real timing events from WorkflowTracer |
| Session status | Always "completed" immediately | pending → running → completed/failed |
| `make demo` | Prints "not yet implemented" | Prints real workflow output |
| Test count | 271 | 290 (19 new) |

**Status:** Completed ✅
