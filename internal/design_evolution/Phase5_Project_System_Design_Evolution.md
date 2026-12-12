# Phase 5 — Project System Design Evolution

> This document traces how the system design grows across the three sub-tasks of Phase 5.
> Each diagram shows the state of the architecture **at the end of that sub-task**.
> Mermaid diagrams render on GitHub, GitLab, and most modern markdown viewers.

---

## Overview of Phase 5 (LLM and Schema Foundation)

Phase 5 introduces the AI intelligence layer and the shared data vocabulary that the rest of the
system depends on. No new HTTP routes are added; all changes are internal.

| Sub-Task | What It Adds |
|----------|-------------|
| P5-1 | `backend/app/core/llm.py` — `get_llm()` and `get_embedding_model()` for 8 providers |
| P5-2 | `FakeLLM` and `FakeEmbeddings` inside `llm.py` — deterministic offline stand-ins |
| P5-3 | `backend/app/schemas/common.py` — `Evidence`, `SubQuestion`, `ResearchState`, `StrategyEnum` |

---

## System State Inherited from Phases 1–4

Before Phase 5 starts, the system has HTTP routes, security, a database, seed data, and browse
APIs — but no AI capability and no shared data vocabulary.

```mermaid
flowchart TD
    subgraph core ["Core — Phases 1–3"]
        CFG["config.py\nSettings · get_settings()"]
        LOG["logging.py\nJSON structured log"]
        SEC["security.py\nJWT · require_role()"]
    end

    subgraph api ["API — Phase 4"]
        BR["browse.py\ncustomers, incidents, decisions"]
        RA["research.py\nPOST /research → 202\nGET  /research/:id"]
    end

    subgraph data ["Persistence — Phase 2"]
        DB["SQLite\nresearch_sessions\nworkflow_events\nentities, incidents…"]
    end

    CFG --> SEC
    SEC --> BR
    SEC --> RA
    BR --> DB
    RA --> DB
```

**Gap highlighted by Phase 5:** No LLM. No embeddings. No `Evidence` model. The 13-node research
workflow (Phase 10) cannot be built until these primitives exist.

---

## Design at P5-1 · LLM Provider Abstraction

### What is added

A single module `backend/app/core/llm.py` with two factory functions that read `Settings.llm_provider`
and return the appropriate LangChain object.

```mermaid
flowchart TD
    subgraph config ["Settings (existing)"]
        ENV["llm_provider = 'fake'"]
    end

    subgraph llm ["backend/app/core/llm.py  ← NEW"]
        GETLLM["get_llm()\nreads llm_provider"]
        GETEMB["get_embedding_model()\nreads llm_provider"]

        subgraph providers ["Lazily imported providers"]
            FAKE["fake\n(built-in, always works)"]
            OAI["openai\n(langchain-openai)"]
            ANT["anthropic\n(langchain-anthropic)"]
            AZU["azure\n(langchain-openai)"]
            BDR["bedrock\n(langchain-aws)"]
            VTX["vertex\n(langchain-google-vertexai)"]
            COH["cohere\n(langchain-cohere)"]
            HF["huggingface\n(langchain-huggingface)"]
        end

        GETLLM --> FAKE
        GETLLM --> OAI
        GETLLM --> ANT
        GETLLM --> AZU
        GETLLM --> BDR
        GETLLM --> VTX
        GETLLM --> COH
        GETLLM --> HF
    end

    ENV -->|"provider key"| GETLLM
    ENV -->|"provider key"| GETEMB

    subgraph consumers ["Future consumers (Phase 9–11)"]
        NODES["workflow nodes\nagents/nodes/*.py"]
        RAG["rag/retriever.py\nrag/ingest.py"]
    end

    GETLLM -->|"BaseLLM"| NODES
    GETEMB -->|"Embeddings"| RAG
```

### Key design decision: Strategy Pattern

The `get_llm()` function acts as a **factory** — it returns a configured object without the caller
knowing the concrete class. All 8 providers implement the same `BaseLLM` interface from LangChain.
This is the **Strategy Pattern**: the strategy (which provider) is chosen at runtime via config.

```mermaid
classDiagram
    class BaseLLM {
        <<LangChain interface>>
        +invoke(prompt) str
        +_generate(prompts) LLMResult
    }

    class FakeLLM {
        +_llm_type = "fake"
        +responses: dict
        +_generate(prompts) LLMResult
    }

    class ChatOpenAI {
        +model: str
        +api_key: str
    }

    class ChatAnthropic {
        +model: str
        +api_key: str
    }

    class get_llm {
        <<factory function>>
        reads Settings.llm_provider
        returns one of the providers
    }

    BaseLLM <|-- FakeLLM
    BaseLLM <|-- ChatOpenAI
    BaseLLM <|-- ChatAnthropic
    get_llm --> BaseLLM : returns
```

---

## Design at P5-2 · Fake LLM and Fake Embeddings

### What is added

`FakeLLM` and `FakeEmbeddings` are both implemented inside `llm.py`. They are automatically chosen
when `llm_provider = "fake"` (the default).

```mermaid
flowchart LR
    subgraph offline ["Offline mode  LLM_PROVIDER=fake"]
        subgraph FakeLLM["FakeLLM"]
            DISPATCH["_pick_fake_response(prompt)"]
            RESP["Scripted responses:\nintent → JSON\ncomplexity → JSON\ndecompose → JSON\nsynthesize → cited text"]
        end

        subgraph FakeEmb["FakeEmbeddings"]
            HASH["SHA-256 hash of text"]
            VEC["1,536-dim unit vector\n(deterministic, normalised)"]
        end

        DISPATCH --> RESP
        HASH --> VEC
    end

    PROMPT["Workflow node\n(any prompt)"] --> DISPATCH
    TEXT["Document chunk\nor query text"] --> HASH
```

### Why SHA-256 for embeddings?

The requirement is *consistent* vectors, not *meaningful* ones. SHA-256 gives:
- **Determinism:** same text → same vector, forever
- **Uniform distribution:** bytes are spread evenly, so cosine similarity comparisons behave sensibly
- **No dependency:** standard library, no ML packages

After hashing, the vector is normalised to unit length so cosine similarity (the standard measure
in vector search) produces values in `[-1, 1]` as expected.

```mermaid
flowchart LR
    T["text: 'Payments API'"] -->|"SHA-256"| B["32 raw bytes"]
    B -->|"extend to 1536 dims\nvia iterated SHA-256"| R["1536 raw floats"]
    R -->|"divide by magnitude"| U["unit-length vector\n‖v‖ = 1.0"]
```

---

## Design at P5-3 · Evidence Schema and ResearchState

### What is added

A new module `backend/app/schemas/common.py` with four classes that form the data backbone of the
research workflow.

```mermaid
classDiagram
    class SourceTypeEnum {
        <<Enum>>
        document
        sql
        graph
    }

    class StrategyEnum {
        <<Enum>>
        vector
        sql
        graph
        hybrid
    }

    class Evidence {
        +id: str
        +source_type: SourceTypeEnum
        +locator: str
        +content: str
        +score: float
        +metadata: dict
    }

    class SubQuestion {
        +id: str
        +text: str
        +strategy: StrategyEnum
        +evidence: list~Evidence~
        +answered: bool
    }

    class ResearchState {
        <<TypedDict>>
        +session_id: str
        +question: str
        +intent: str
        +entities: list
        +time_range: str
        +complexity: str
        +sub_questions: list
        +evidence: list
        +strategies_used: list
        +corrective_rounds: int
        +verification_ratio: float
        +answer: str
        +citation_valid: bool
        +errors: list
    }

    SubQuestion "1" --> "*" Evidence : contains
    ResearchState "1" --> "*" SubQuestion : carries
    Evidence --> SourceTypeEnum : typed by
    SubQuestion --> StrategyEnum : routed via
```

### How ResearchState flows through the 13-node workflow

```mermaid
flowchart TD
    START([ResearchState\nsession_id\nquestion]) --> AQ

    AQ["analyze_query\nAdds: intent, entities,\ntime_range, needs_* flags"]
    AC["assess_complexity\nAdds: complexity\n(simple|moderate|complex)"]
    DC["decompose\nAdds: sub_questions list\neach with id + text"]
    RR["route_retrieval\nAdds: strategy field\nto each sub_question"]
    RET["retrieval\nAdds: evidence list\nto each sub_question"]
    CE["collect_evidence\nMerges + dedupes evidence\nAssigns ev-001, ev-002…"]
    CM["check_missing_evidence\nFlags unanswered sub-questions"]
    CR["corrective_retrieval\nRe-runs retrieval once\n(MAX_CORRECTIVE_ROUNDS=1)"]
    VE["verify_evidence\nAdds: verification_ratio"]
    SA["synthesize_answer\nAdds: answer with [n] markers"]
    VC["verify_citations\nAdds: citation_valid\ninvalid_citations"]
    END([Final ResearchState\nhas all fields populated])

    AQ --> AC --> DC --> RR --> RET --> CE --> CM
    CM -->|"gaps found"| CR --> VE
    CM -->|"no gaps"| VE
    VE --> SA --> VC --> END
```

---

## Full Architecture After Phase 5

```mermaid
flowchart TD
    subgraph core ["backend/app/core/"]
        CFG["config.py\nSettings"]
        SEC["security.py\nJWT · RBAC"]
        LLM["llm.py  ← NEW\nget_llm()\nget_embedding_model()\nFakeLLM · FakeEmbeddings"]
    end

    subgraph schemas ["backend/app/schemas/"]
        COMMON["common.py  ← NEW\nEvidence · SubQuestion\nResearchState · StrategyEnum"]
        BROWSE["browse.py\nCustomerOut · IncidentOut…"]
        RESEARCH["research.py\nResearchSessionOut\nWorkflowEventOut"]
    end

    subgraph api ["backend/app/api/"]
        BR["browse.py"]
        RA["research.py"]
    end

    subgraph data ["Persistence"]
        DB["SQLite"]
    end

    CFG --> LLM
    CFG --> SEC
    SEC --> BR
    SEC --> RA
    BR --> BROWSE
    RA --> RESEARCH
    LLM -.->|"used in Phase 6+"| COMMON
    COMMON -.->|"Evidence flows\nthrough workflow\nPhase 10+"| RA
    BR --> DB
    RA --> DB
```

### What Phase 5 unblocks

| Phase | Depends on Phase 5 for |
|-------|------------------------|
| Phase 6 — RAG Pipeline | `get_embedding_model()` to index documents; `Evidence` as the return type of all retrievers |
| Phase 7 — Guardrails | `Evidence` to attach security flags (`metadata.flagged = True`) |
| Phase 8 — Memory | `StrategyEnum` for routing decisions stored in memory |
| Phase 9 — Rules | `get_llm()` for LLM-assisted routing fallback; `StrategyEnum` for route typing |
| Phase 10 — Workflow nodes | `ResearchState` as the state container; `Evidence` / `SubQuestion` as payload types |
| Phase 11 — Orchestration | Full `ResearchState` TypedDict for LangGraph `StateGraph` |
