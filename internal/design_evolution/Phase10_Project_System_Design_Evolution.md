# Phase 10 — Project System Design Evolution

> This document traces how the system design grows across the nine sub-tasks of Phase 10.
> Each diagram shows the state of the architecture **at the end of that sub-task group**.

---

## Overview of Phase 10 (Research Workflow Nodes)

Phase 10 builds the 9-node LangGraph workflow that processes every research question.
Each node is a pure function: it reads from `ResearchState` and returns a partial state
dict with its own output keys.

| Sub-Task | Node | Key Output |
|----------|------|-----------|
| P10-1 | analyze_query | intent, entities, time_range, needs_* flags |
| P10-2 | assess_complexity | complexity (simple/moderate/complex) |
| P10-3 | decompose | sub_questions list |
| P10-4 | route_retrieval | confirmed strategies_used |
| P10-5 | collect_evidence | evidence list with stable ids |
| P10-6a | check_missing_evidence | _unanswered_ids |
| P10-6b | corrective_retrieval | updated evidence, corrective_rounds++ |
| P10-7 | verify_evidence | verification_ratio |
| P10-8 | synthesize_answer | answer (with preamble + scrubbing) |
| P10-9 | verify_citations | citation_valid, invalid_citations |

---

## System State Inherited from Phase 9

Before Phase 10, the platform has all the building blocks but no orchestrated pipeline.
Rules, agents, and retrievers exist as standalone components.

```mermaid
flowchart LR
    subgraph Available["Available Components (Phases 1-9)"]
        RULES["Rules Engine\nagents/rules.py"]
        SQLA["SQL Agent"]
        GRAPHA["Graph Agent"]
        VRETR["Hybrid Retriever"]
        MEM["Memory Service"]
        GUARD["Guardrails"]
    end

    note["Gap: no pipeline connects these components in a research workflow"]
    style note fill:#fff9c4
```

---

## P10-1 & P10-2: Analysis + Complexity Nodes

The first two nodes establish what the question is about and how hard it is.
LLM output is post-processed by rules to guarantee correctness.

```mermaid
flowchart TD
    subgraph Nodes1["Nodes 1-2 — NEW P10-1, P10-2"]
        AQ["analyze_query(state)\n→ intent, entities,\n   time_range, needs_*"]
        AC["assess_complexity(state)\n→ complexity\n   simple|moderate|complex"]
    end

    subgraph Rules["agents/rules.py"]
        AAR["apply_analysis_rules\n(override LLM entity/time/flags)"]
    end

    subgraph LLM["LLM (Phase 5)"]
        FLLM["FakeLLM / real LLM\nprompt → JSON output"]
    end

    Q([Question]) --> AQ
    AQ --> FLLM
    FLLM --> AAR
    AAR --> AQ
    AQ --> AC
    AC --> FLLM

    style Nodes1 fill:#e8f5e9
```

**Deterministic guarantee:** `assess_complexity` takes the MAX of (rule-derived level, LLM level).
A complex question is never downgraded to simple.

---

## P10-3 & P10-4: Decompose + Route Nodes

For complex questions, `decompose` breaks the question into sub-questions.
`route_retrieval` is the final validation gate on strategies.

```mermaid
flowchart TD
    subgraph Nodes34["Nodes 3-4 — NEW P10-3, P10-4"]
        DEC["decompose(state)\n→ sub_questions list"]
        ROUTE["route_retrieval(state)\n→ strategies_used confirmed"]
    end

    subgraph Rules2["agents/rules.py"]
        ADR["apply_decomposition_rules\ncap, dedup, fill ids"]
        ARR["apply_routing_rules\nkeyword overrides"]
    end

    subgraph SQ["Sub-questions"]
        SQ1["sq1: Which customers? → graph"]
        SQ2["sq2: What incidents? → sql"]
        SQ3["sq3: Which teams? → graph"]
        SQ4["sq4: What decisions? → hybrid"]
    end

    DEC --> ADR --> ARR --> SQ
    SQ --> ROUTE

    style Nodes34 fill:#e8f5e9
    style SQ fill:#e3f2fd
```

**Simple path:** When `complexity == "simple"`, `decompose` skips the LLM entirely and
returns a single sub-question routed to "vector".

---

## P10-5: Collect Evidence — The Central Dispatch Node

`collect_evidence` is the most active node.  It dispatches each sub-question to the
correct specialist and merges all results.

```mermaid
flowchart TD
    subgraph Node5["Node 5 — NEW P10-5"]
        CE["collect_evidence(state)\nfor each sub_question:\n  dispatch → merge → dedup → id-stamp"]
    end

    subgraph Dispatch["Dispatch by strategy"]
        SQL_D["strategy=sql → SQLAgent.run()"]
        GRAPH_D["strategy=graph → GraphAgent.run()"]
        VEC_D["strategy=vector → HybridRetriever.search()"]
        HYB_D["strategy=hybrid → Hybrid + Graph"]
    end

    subgraph Evidence["Evidence Output"]
        EV["ev-001: sql, '3 incidents found…'\nev-002: graph, 'Acme Corp impacted…'\nev-003: graph, 'Payments Team owns…'\n...9 items total"]
    end

    subgraph Agents2["Specialists (Phase 9)"]
        SQLA2["SQLAgent"]
        GRAPHA2["GraphAgent"]
        VRETR2["HybridRetriever"]
    end

    CE --> SQL_D & GRAPH_D & VEC_D & HYB_D
    SQL_D --> SQLA2
    GRAPH_D --> GRAPHA2
    VEC_D --> VRETR2
    HYB_D --> VRETR2 & GRAPHA2
    SQLA2 & GRAPHA2 & VRETR2 --> Evidence

    style Node5 fill:#e8f5e9
    style Evidence fill:#c8e6c9
```

**Deduplication:** Content hashes prevent the same evidence appearing twice when
multiple strategies return overlapping results.

---

## P10-6: Corrective Loop — Check + Retry Nodes

The corrective loop is the only backward edge in the workflow.  It checks whether any
sub-questions were unanswered, and retries them once with an escalated strategy.

```mermaid
flowchart TD
    subgraph Loop["Corrective Loop — NEW P10-6a, P10-6b"]
        CME["check_missing_evidence(state)\n→ _unanswered_ids"]
        CR["corrective_retrieval(state)\nescalate strategy → hybrid\nretry unanswered sqs\ncorrective_rounds++"]
    end

    subgraph Guard["CLAUDE.md Invariant 3"]
        BOUND["corrective_rounds >= MAX_CORRECTIVE_ROUNDS\n→ skip, never loop forever"]
    end

    CE2([collect_evidence done]) --> CME
    CME -- "unanswered_ids not empty\nAND rounds < MAX" --> CR
    CR -- "re-runs retrieval" --> CE2_2([updated evidence])
    CME -- "all answered\nOR rounds = MAX" --> NEXT([verify_evidence])
    CR --> BOUND

    style Loop fill:#fff3e0
    style BOUND fill:#ffe0b2
```

---

## P10-7 & P10-8 & P10-9: Verification + Synthesis Nodes

The final three nodes verify evidence coverage, synthesise the answer, and validate
citations.  CLAUDE.md invariant 5 keeps the two verification nodes separate.

```mermaid
flowchart TD
    subgraph Nodes789["Nodes 7-8-9 — NEW P10-7, P10-8, P10-9"]
        VE["verify_evidence(state)\n→ verification_ratio\n(answered_sqs / total_sqs)"]
        SA["synthesize_answer(state)\nLLM writes cited answer\n→ add_safety_preamble\n→ validate_output\n→ scrub_secrets"]
        VC["verify_citations(state)\nextract [n] patterns\n→ citation_valid\n→ invalid_citations"]
    end

    subgraph Safety3["Guardrails (Phase 7)"]
        SP["add_safety_preamble"]
        VO["validate_output"]
        SS["scrub_secrets"]
    end

    EVID([evidence]) --> VE
    VE --> SA
    SA --> SP --> VO --> SS
    SS --> VC
    VC --> ANSWER([Final safe cited answer])

    style Nodes789 fill:#e8f5e9
    style Safety3 fill:#fff3e0
    style ANSWER fill:#c8e6c9
```

**Two-node verification explained:**
- `verify_evidence` answers: "Do we HAVE evidence for each sub-question?"
- `verify_citations` answers: "Did the AI correctly REFERENCE that evidence?"
These are distinct questions and must remain distinct nodes.

---

## End-of-Phase System Design: Complete Workflow Pipeline

The full 9-node workflow with all decision paths.

```mermaid
flowchart TD
    START([Question received]) --> AQ2["analyze_query"]
    AQ2 --> AC2["assess_complexity"]
    AC2 --> DEC2["decompose"]
    DEC2 --> RR2["route_retrieval"]
    RR2 --> CE3["collect_evidence\n(dispatches to SQL/Graph/Vector agents)"]
    CE3 --> CME2["check_missing_evidence"]

    CME2 -- "unanswered + rounds < MAX" --> CR2["corrective_retrieval"]
    CR2 --> CE3

    CME2 -- "all answered OR max rounds" --> VE2["verify_evidence"]
    VE2 --> SA2["synthesize_answer\n(LLM + guardrails)"]
    SA2 --> VC2["verify_citations"]
    VC2 --> END([Safe cited answer])

    subgraph Rules3["Deterministic Rules applied at:"]
        R1["AQ: entity extraction override"]
        R2["AC: complexity floor"]
        R3["DEC: cap + dedup + strategy override"]
        R4["RR: final strategy validation"]
    end

    style START fill:#1565c0,color:#fff
    style END fill:#2e7d32,color:#fff
    style Rules3 fill:#fff3e0
```

---

## Key Design Decisions

| Decision | Why |
|----------|-----|
| Each node returns a partial state dict | LangGraph merges partials; nodes stay independently testable |
| Simple questions skip LLM in decompose | Avoids unnecessary API call; deterministic single-sub-question path |
| Corrective loop is a back-edge, not a separate branch | LangGraph handles conditional routing; keeps graph acyclic except for the one loop |
| Citation IDs are positional (`[1]` = first evidence) AND id-based (`ev-001`) | Two resolution methods tolerate different answer formats |
| Guardrail pipeline in synthesize_answer not in verify_citations | Safety gates belong at the production point, not the verification point |
