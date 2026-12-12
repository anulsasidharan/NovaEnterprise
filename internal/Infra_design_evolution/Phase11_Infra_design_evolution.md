# Phase 11 — Infrastructure Design Evolution

> This document explains the infrastructure wiring, component routing, and
> storage topology changes introduced in Phase 11 (Graph Orchestration and Research Service).
> Phase 11 is the first phase where a research question produces a real answer
> through the complete 10-node LangGraph pipeline.

---

## Infrastructure Baseline (Phases 1–10)

After Phase 10, all 10 nodes exist as Python functions in `agents/nodes/`.
The FastAPI layer has a stub at `POST /api/v1/research` that returns a
placeholder answer.  No graph, no service, no real workflow runs.

```mermaid
graph LR
    subgraph HTTP["HTTP Layer (:8001)"]
        API_STUB["research.py\n(Phase 4 stub)\n_sessions dict\n_simulate_workflow()"]
    end

    subgraph Nodes["Nodes — exist but unwired"]
        N1["analyze_query.py"]
        N2["assess_complexity.py"]
        N3["...8 more..."]
    end

    note["These nodes are standalone functions.\nNothing calls them in sequence.\nNo real answer is ever produced."]
    style note fill:#fff9c4
```

---

## P11-1: Checkpointer Wired to Process Memory

`agents/checkpointer.py` introduces an in-memory dict keyed by `thread_id`
(= `session_id`).  LangGraph will call `put()` / `get()` as it runs the graph.

```mermaid
graph TD
    subgraph AppProcess["App Process (single Python process)"]
        subgraph Chkpt["agents/checkpointer.py ← NEW"]
            IC["InMemoryCheckpointer\n_store: dict[str, list]"]
            IC_PUT["put(config, snapshot)"]
            IC_GET["get(config) → snapshot | None"]
        end

        subgraph Memory["Process RAM"]
            CK_MEM["checkpointer._store\n{thread_id: [snapshot_1, snapshot_2, ...]}"]
        end
    end

    IC_PUT --> CK_MEM
    IC_GET --> CK_MEM

    note2["No network call.\nNo disk write.\nAll in RAM — survives for the process lifetime only."]
    style note2 fill:#e8f5e9
```

**Storage topology:** Pure in-memory dict.  Zero latency.  Cleared on process restart.

---

## P11-2: LangGraph Graph Built in Memory

`agents/graph.py` wires 10 nodes into a `StateGraph`.  When compiled,
LangGraph produces a `CompiledGraph` object held in memory.

Each `graph.invoke()` call allocates a new `ResearchState` TypedDict,
threads it through all nodes sequentially (one at a time, same thread),
and returns the final state.

```mermaid
graph TD
    subgraph GraphBuild["build_graph() — called at workflow start"]
        SG["StateGraph(ResearchState)"]
        N1_B["add_node: analyze_query"]
        N2_B["add_node: assess_complexity"]
        N3_B["add_node: ... 8 more ..."]
        CE_B["add_conditional_edges:\ncheck_missing_evidence\n→ corrective_retrieval | verify_evidence"]
        COMPILE["graph.compile() → CompiledGraph"]
    end

    subgraph Invoke["graph.invoke(initial_state, config)"]
        THREAD["Single thread execution\nNode 1 → Node 2 → ... → Node 10 → END"]
        STATE["ResearchState dict\nflows through every node\neach node returns partial update"]
    end

    SG --> N1_B --> N2_B --> N3_B --> CE_B --> COMPILE
    COMPILE --> Invoke

    style GraphBuild fill:#e8f5e9
    style Invoke fill:#e3f2fd
```

**Key infrastructure fact:** `graph.invoke()` is **synchronous** and **single-threaded**.
The graph runs one node at a time in the calling thread.  There are no background
threads inside LangGraph itself.  Parallelism comes from FastAPI running `run_workflow`
as a BackgroundTask.

---

## P11-3: Tracer Wraps Nodes — Event Collection Pipeline

The `WorkflowTracer` intercepts each node call and records a timing event.
Events accumulate in a list (one per node execution), then `flush_events()`
returns them all after the graph finishes.

```mermaid
graph LR
    subgraph Tracer["WorkflowTracer (in-process)"]
        TNODE["tracer.node(name)\n→ context manager"]
        TEVENTS["_events: list[WorkflowEvent]"]
        FLUSH["flush_events() → list"]
    end

    subgraph NodeExec["Node Execution (wrapped)"]
        ENTER["__enter__: record started_at, t0"]
        CALL["fn(state) — actual node logic"]
        EXIT["__exit__: record completed_at, duration_ms, error"]
    end

    subgraph Output["Event Record"]
        WEV["WorkflowEvent\n• id: evt-xxxxxxxx\n• node_name\n• started_at / completed_at\n• duration_ms\n• error | None"]
    end

    TNODE --> ENTER
    ENTER --> CALL --> EXIT
    EXIT --> WEV
    WEV --> TEVENTS
    TEVENTS --> FLUSH

    style Tracer fill:#e8f5e9
    style NodeExec fill:#fff3e0
    style Output fill:#e3f2fd
```

**Event storage:** Pure in-memory list in the `WorkflowTracer` instance.
One tracer instance per session.  Flushed to `ResearchService._events` after
the graph completes.

---

## P11-4: Full Request-Response Infrastructure

This diagram shows the complete request lifecycle from HTTP client to final
answer, including all infrastructure components.

```mermaid
sequenceDiagram
    participant C as HTTP Client
    participant API as FastAPI (:8001)<br/>api/research.py
    participant SVC as ResearchService<br/>services/research_service.py
    participant BG as BackgroundTask<br/>(same process, deferred)
    participant GRAPH as LangGraph Graph<br/>agents/graph.py
    participant NODES as 10 Workflow Nodes<br/>agents/nodes/
    participant STORE as In-Memory Store<br/>_sessions + _events dicts

    C->>API: POST /api/v1/research {question}
    API->>SVC: create_session(question, user_id)
    SVC->>STORE: _sessions[id] = {status: "pending"}
    SVC-->>API: session_id
    API->>BG: add_task(run_workflow, session_id, question)
    API-->>C: 202 {session_id, status:"pending"}

    Note over C,API: 202 sent immediately — client gets session_id

    BG->>SVC: run_workflow(session_id, question)
    SVC->>STORE: status = "running"
    SVC->>GRAPH: build_graph(tracer)
    GRAPH->>NODES: invoke(initial_state)
    NODES-->>GRAPH: partial state updates
    GRAPH-->>SVC: final_state
    SVC->>STORE: _events[id] = tracer.flush_events()
    SVC->>STORE: status = "completed", answer, evidence_count, ...

    loop Poll every 2 seconds
        C->>API: GET /api/v1/research/{id}
        API->>SVC: get_session(id)
        SVC->>STORE: _sessions[id]
        SVC-->>API: ResearchSessionOut
        API-->>C: {status, answer, ...}
    end

    C->>API: GET /api/v1/research/{id}/events
    API->>SVC: get_events(id)
    SVC->>STORE: _events[id]
    API-->>C: WorkflowEventsOut
```

---

## Component Wiring Diagram (Post Phase 11)

```mermaid
graph TB
    subgraph HTTP["HTTP Layer (:8001)"]
        ROUTER["FastAPI Router\napi/research.py"]
    end

    subgraph ServiceLayer["Service Layer"]
        RS["ResearchService\nservices/research_service.py\n• create_session()\n• run_workflow()\n• get_session()\n• get_events()"]
    end

    subgraph WorkflowLayer["Workflow Layer"]
        GRAPH["CompiledGraph\nagents/graph.py\nbuild_graph(tracer)"]
        TRACER["WorkflowTracer\ncore/observability.py"]
        CHKPT["InMemoryCheckpointer\nagents/checkpointer.py"]
    end

    subgraph NodeLayer["Node Layer (agents/nodes/)"]
        N1["analyze_query"]
        N2["assess_complexity"]
        N3["decompose"]
        N4["route_retrieval"]
        N5["collect_evidence"]
        N6["check_missing_evidence"]
        N7["corrective_retrieval"]
        N8["verify_evidence"]
        N9["synthesize_answer"]
        N10["verify_citations"]
    end

    subgraph InfraLayer["Infrastructure (Phases 1-10)"]
        LLM["get_llm() / FakeLLM"]
        RULES["agents/rules.py"]
        SQL_A["SQLAgent"]
        GRAPH_A["GraphAgent"]
        VEC["HybridRetriever"]
        MEM["MemoryService"]
        GUARD["Guardrails"]
    end

    subgraph Storage["In-Memory Storage (Phase 11)"]
        SES_STORE["_sessions dict"]
        EVT_STORE["_events dict"]
        CHK_STORE["checkpointer._store dict"]
    end

    ROUTER --> RS
    RS --> GRAPH
    RS --> TRACER
    GRAPH --> N1 & N2 & N3 & N4 & N5 & N6 & N7 & N8 & N9 & N10
    TRACER -.->|"wraps"| N1 & N2 & N3 & N4 & N5 & N6 & N7 & N8 & N9 & N10
    GRAPH -.->|"checkpoint"| CHKPT
    N5 --> SQL_A & GRAPH_A & VEC
    N1 & N2 & N3 & N4 --> LLM & RULES
    N9 --> GUARD
    RS --> SES_STORE & EVT_STORE
    CHKPT --> CHK_STORE
```

---

## Storage Topology Summary

| Store | Type | Lives in | Cleared on | Phase |
|-------|------|----------|------------|-------|
| `_sessions` dict | dict[id → ResearchSessionOut] | RAM (ResearchService) | Process restart | P11 |
| `_events` dict | dict[id → list[WorkflowEventOut]] | RAM (ResearchService) | Process restart | P11 |
| `checkpointer._store` | dict[thread_id → list[entry]] | RAM (InMemoryCheckpointer) | Process restart | P11 |
| Redis (memory, short-term) | fakeredis | RAM | Process restart | P8 |
| SQLite (memory, long-term) | sqlite file | `data/memory.db` | Never (file) | P8 |
| Vector store | In-memory index | RAM (VectorStoreService) | Process restart | P6 |
| Graph store | In-memory adjacency lists | RAM (GraphStoreService) | Process restart | P6 |

**Production migration path (non-goal):** Replace in-memory dicts with SQLAlchemy rows
(for `_sessions`/`_events`) and `langgraph-checkpoint-postgres` (for checkpoints).

---

## Network Topology (Offline / Development Mode)

```mermaid
graph LR
    subgraph LocalMachine["Local Machine"]
        subgraph AppProcess["Python Process (:8001)"]
            FastAPI["FastAPI app"]
            ResearchSvc["ResearchService"]
            LangGraphW["LangGraph Graph"]
            FakeLLM["FakeLLM (no network)"]
            FakeRedis["fakeredis (in-process)"]
            SQLiteDB["SQLite: data/enterprise.db\ndata/memory.db"]
            InMemVector["In-Memory VectorStore"]
            InMemGraph["In-Memory GraphStore"]
        end
    end

    Browser["Browser / curl"] -->|"HTTP :8001"| FastAPI
    FastAPI --> ResearchSvc --> LangGraphW
    LangGraphW --> FakeLLM
    LangGraphW --> InMemVector & InMemGraph
    ResearchSvc --> FakeRedis
    ResearchSvc --> SQLiteDB

    style FakeLLM fill:#e8f5e9
    style FakeRedis fill:#e8f5e9
    style InMemVector fill:#e8f5e9
    style InMemGraph fill:#e8f5e9
```

**Zero external network calls** in offline mode.  `make test` and `make demo`
run entirely within the local process.

**Status:** Completed ✅
