# Phase 10 — Infrastructure Design Evolution

> This document explains the infrastructure wiring, component routing, and
> storage topology changes introduced in Phase 10 (Research Workflow Nodes).
> Phase 10 completes the agent execution layer.  The main infrastructure
> addition is the **LangGraph state machine** wired to all previously built components.

---

## Infrastructure Baseline (Phases 1–9)

After Phase 9, all building blocks exist.  The missing piece is the orchestration
layer that connects them in a research workflow.

```mermaid
graph LR
    subgraph Available["Available (Phases 1-9)"]
        RULES_B["rules.py"]
        SQLA_B["SQLAgent"]
        GA_B["GraphAgent"]
        VRETR_B["HybridRetriever"]
        MEM_B["MemoryService"]
        GUARD_B["Guardrails"]
        LLM_B["LLM"]
    end

    note["These components exist in isolation.\nPhase 10 connects them in a pipeline."]
    style note fill:#fff9c4
```

---

## P10-1 & P10-2: First Two Nodes Added

`analyze_query.py` and `assess_complexity.py` are the first two pipeline nodes.
They form the **question intake** stage of the workflow.

```mermaid
graph TD
    subgraph AppProcess["App Process"]
        subgraph Nodes12["agents/nodes/ ← NEW P10-1, P10-2"]
            AQ_N["analyze_query.py\nreads: state.question\nwrites: intent, entities,\n       time_range, needs_*"]
            AC_N["assess_complexity.py\nreads: intent, entities, needs_*\nwrites: complexity"]
        end

        subgraph Core_10["Core"]
            LLM_10["get_llm()"]
        end

        subgraph Rules_10["agents/rules.py"]
            AAR_10["apply_analysis_rules()"]
        end
    end

    subgraph State10["ResearchState (TypedDict, in-process)"]
        S1["question → intent → complexity"]
    end

    AQ_N --> LLM_10
    LLM_10 -- "JSON response" --> AAR_10
    AAR_10 -- "entity/time/flag override" --> AQ_N
    AQ_N --> State10
    AC_N --> LLM_10
    AC_N --> State10

    style Nodes12 fill:#e8f5e9
    style State10 fill:#e3f2fd
```

**State flow:**
```
ResearchState["question"] 
  → analyze_query → state["intent"], state["entities"], state["time_range"]
  → assess_complexity → state["complexity"]
```

---

## P10-3 & P10-4: Decompose and Route Nodes

`decompose.py` and `route_retrieval.py` transform a single question into a list of
routed sub-questions.

```mermaid
graph TD
    subgraph Nodes34_10["agents/nodes/ ← NEW P10-3, P10-4"]
        DEC_10["decompose.py\nreads: complexity, question, entities\nwrites: sub_questions list"]
        ROUTE_10["route_retrieval.py\nreads: sub_questions\nwrites: sub_questions (corrected strategies),\n        strategies_used"]
    end

    subgraph Rules34["agents/rules.py"]
        ADR_10["apply_decomposition_rules()"]
        ARR_10["apply_routing_rules()"]
    end

    subgraph LLM34["LLM (for complex questions only)"]
        FLLM34["FakeLLM → 4 sub-questions JSON"]
    end

    DEC_10 -- "complexity=complex" --> FLLM34 --> ADR_10
    DEC_10 -- "complexity=simple" --> ADR_10
    ADR_10 --> ARR_10 --> ROUTE_10

    style Nodes34_10 fill:#e8f5e9
```

**Simple vs complex path:**
- `simple` → LLM skipped → 1 sub-question, strategy "vector"
- `complex` → LLM generates up to 4 sub-questions → rules correct strategies

---

## P10-5: Collect Evidence — The Dispatch Hub

`collect_evidence.py` is the central dispatcher.  It connects each sub-question to the
correct specialist agent and merges all evidence into one list.

```mermaid
graph TD
    subgraph CE_Node["agents/nodes/collect_evidence.py ← NEW P10-5"]
        CE_10["collect_evidence(state)\nfor each sub_question → dispatch()"]
    end

    subgraph Dispatch_10["Dispatch Router (in collect_evidence)"]
        DSQL["strategy=sql → SQLAgent.run()"]
        DGRAPH["strategy=graph → GraphAgent.run()"]
        DVEC["strategy=vector → retrieve(query, vector)"]
        DHYB["strategy=hybrid → retrieve(query, hybrid)\n                  + GraphAgent.run()"]
    end

    subgraph Agents_10["Phase 9 Specialists"]
        SQLA_10["SQLAgent → SQLRetriever → SQLite :memory:"]
        GA_10["GraphAgent → GraphStoreService → In-Memory Graph"]
        VR_10["HybridRetriever → VectorStore → In-Memory Vectors"]
    end

    subgraph Output_10["Output"]
        EV_10["evidence list\nev-001…ev-N\ndeduped by MD5(content)"]
    end

    CE_10 --> DSQL & DGRAPH & DVEC & DHYB
    DSQL --> SQLA_10
    DGRAPH --> GA_10
    DVEC & DHYB --> VR_10
    DHYB --> GA_10
    SQLA_10 & GA_10 & VR_10 --> EV_10

    style CE_Node fill:#e8f5e9
    style Output_10 fill:#c8e6c9
```

**Evidence ID assignment:**
- After deduplication, items are renumbered sequentially: `ev-001`, `ev-002`, …
- Citation `[1]` in the answer → `ev-001`, `[2]` → `ev-002`, etc.

---

## P10-6: Corrective Loop — The Retry Back-Edge

The corrective loop introduces the only backward edge in the workflow.  It is bounded
by `MAX_CORRECTIVE_ROUNDS` (default: 1).

```mermaid
graph TD
    CE_L["collect_evidence\n(first pass)"] --> CME_L["check_missing_evidence\n(_unanswered_ids)"]

    CME_L -- "unanswered + rounds < MAX" --> CR_L["corrective_retrieval\n(retry with hybrid strategy)"]
    CR_L -- "new evidence items merged" --> CE_L

    CME_L -- "all answered\nOR rounds >= MAX" --> NEXT_L["verify_evidence"]

    subgraph Bound["CLAUDE.md Invariant 3"]
        MAX_L["MAX_CORRECTIVE_ROUNDS = 1\nLoop terminates — always"]
    end

    CR_L --> MAX_L

    style Bound fill:#fff3e0
    style CR_L fill:#e8f5e9
    style CME_L fill:#e8f5e9
```

**State mutations in the loop:**
- `corrective_rounds` incremented on each pass
- New evidence items appended to `state["evidence"]`
- Updated sub-questions written back with `answered = True` if evidence found

---

## P10-7 & P10-8 & P10-9: Verification and Synthesis

The final three nodes complete the pipeline.  `synthesize_answer` is the only node
that calls the LLM after `decompose`.

```mermaid
graph TD
    subgraph Nodes789_10["agents/nodes/ ← NEW P10-7, P10-8, P10-9"]
        VE_10["verify_evidence.py\ncompute verification_ratio\n(no LLM, pure arithmetic)"]
        SA_10["synthesize_answer.py\n1. LLM → raw answer\n2. guardrails pipeline:\n   validate_output()\n   add_safety_preamble()\n   scrub_secrets()"]
        VC_10["verify_citations.py\nextract [n] patterns\ncheck ev-N exists\n(no LLM, regex only)"]
    end

    subgraph Guard_10["Guardrails (Phase 7)"]
        GO["validate_output()"]
        GP["add_safety_preamble()"]
        GS["scrub_secrets()"]
    end

    subgraph LLM_SA["LLM (last call in workflow)"]
        LLM_S["FakeLLM / real LLM\nprompt: question + numbered evidence\n→ answer with [n] citations"]
    end

    VE_10 --> SA_10
    SA_10 --> LLM_S --> GO --> GP --> GS
    GS --> VC_10
    VC_10 --> FINAL_10(["Final answer\n+ citation_valid + verification_ratio"])

    style Nodes789_10 fill:#e8f5e9
    style Guard_10 fill:#fff3e0
    style FINAL_10 fill:#2e7d32,color:#fff
```

---

## Complete Phase 10 Process and I/O Map

```mermaid
graph TD
    subgraph AppProcess_F["Backend App Process :8001"]
        subgraph AllNodes["agents/nodes/ — 9 nodes"]
            AQ_F["analyze_query"]
            AC_F["assess_complexity"]
            DEC_F["decompose"]
            RR_F["route_retrieval"]
            CE_F["collect_evidence"]
            CME_F["check_missing_evidence"]
            CR_F["corrective_retrieval"]
            VE_F["verify_evidence"]
            SA_F["synthesize_answer"]
            VC_F["verify_citations"]
        end

        subgraph IO_F["I/O per node"]
            LLM_F[("LLM API\nor FakeLLM\n(AQ, AC, DEC, SA)")]
            RULE_F["Rules Engine\n(AQ, DEC, RR, CR)"]
            SQLA_F["SQLAgent → SQLite"]
            GA_F["GraphAgent → Graph"]
            VR_F["HybridRetriever → Vector"]
            MEM_F["MemoryService → Redis/SQLite"]
        end
    end

    AQ_F & AC_F & DEC_F & SA_F --> LLM_F
    AQ_F & DEC_F & RR_F & CR_F --> RULE_F
    CE_F & CR_F --> SQLA_F & GA_F & VR_F
    AQ_F --> MEM_F

    style AllNodes fill:#e8f5e9
    style IO_F fill:#f5f5f5
```

---

## LLM Call Count per Workflow Run

| Node | LLM Call? | Reason |
|------|-----------|--------|
| analyze_query | ✅ Yes | Extract intent and entities |
| assess_complexity | ✅ Yes | Classify question level |
| decompose | ✅ Yes (complex only) | Generate sub-questions |
| route_retrieval | ❌ No | Rules only |
| collect_evidence | ❌ No | Dispatches to agents, not LLM |
| check_missing_evidence | ❌ No | Arithmetic check |
| corrective_retrieval | ❌ No | Dispatches to agents |
| verify_evidence | ❌ No | Arithmetic (ratio) |
| synthesize_answer | ✅ Yes | Generate cited answer |
| verify_citations | ❌ No | Regex pattern matching |

**Total LLM calls: 3–4 per research session** (3 for simple questions, 4 for complex).

---

## Key Infrastructure Decisions

| Decision | Infrastructure Impact |
|----------|----------------------|
| Nodes return partial state dicts | LangGraph merges them; nodes stay independently testable without LangGraph |
| `ResearchState` is a TypedDict, not a Pydantic model | LangGraph's JSON checkpointer serialises TypedDict natively; Pydantic models need extra conversion |
| LLM is called only 3–4 times per workflow | Minimises cost and latency; most nodes are deterministic |
| Synthesis node applies 3 guardrail steps in-process | No extra service needed; each step is a pure function call |
| `MAX_CORRECTIVE_ROUNDS` enforced in `corrective_retrieval` | Config-driven; production can increase to 2–3 without code changes |
