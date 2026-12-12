# NovaEnterprise — Task Tracker

> Concise checklist for GitHub-visible progress.
> Full spec: `CLAUDE.md` · Problem: `docs/00-problem.md` · PRD: `docs/01-prd.md` · HLD: `docs/02-hld.md`

**Branch convention:** `feature/<repo-name>` (one feature branch per sub-task; open the PR against `main`)
**Status:** `Pending ❌` · `Completed âœ…`

Sub-tasks in the same phase that do not share files can be open at the same time. Do not stack a branch on another feature branch. Merge the listed predecessor first when a row names one.

---

## Phase 1 — Runtime Skeleton

> Depends on: nothing. Unblocks: every later phase.
> Merge order: P1-1 first. P1-2 and P1-4 in parallel after it. P1-3 after P1-2.

| Task | Branch | Status |
|------|--------|--------|
| P1-1 · Settings, config, and JSON structured logging | `feature/backend-config-logging` | Completed âœ… |
| P1-2 · Health routes and request-id middleware | `feature/backend-health-request-id` | Completed âœ… |
| P1-3 · Offline pytest harness and conftest fixtures | `feature/test-harness-offline` | Completed âœ… |
| P1-4 · Makefile, `.env.example`, and project README | `feature/makefile-env-example` | Completed âœ… |

---

## Phase 2 — Persistence and Seed Data

> Depends on: P1-1. Unblocks: Phases 3, 4, 6, 7, and 8.
> Merge order: P2-1 first. P2-2 and P2-3 in parallel after it. P2-4 after P2-2 and P2-3.

| Task | Branch | Status |
|------|--------|--------|
| P2-1 · SQLAlchemy models, enums, and DB bootstrap | `feature/sqlalchemy-models` | Completed âœ… |
| P2-2 · Repository layer (research, document, graph, audit) | `feature/repository-layer` | Completed âœ… |
| P2-3 · Sample data files (teams, employees, services, customers, incidents, decisions, tickets) | `feature/sample-data-files` | Completed âœ… |
| P2-4 · Seed service and document ingest bootstrap | `feature/seed-service-bootstrap` | Completed âœ… |

---

## Phase 3 — Identity and Request Guards

> Depends on: P1-2 and P2-1. Unblocks: Phases 4, 12, and 13.
> Merge order: P3-1 and P3-3 in parallel. P3-2 after P3-1. P3-4 last (it owns middleware order).

| Task | Branch | Status |
|------|--------|--------|
| P3-1 · JWT auth and `require_role` RBAC | `feature/jwt-rbac` | Completed âœ… |
| P3-2 · Demo auth routes and role-scoped tokens | `feature/auth-demo-routes` | Completed âœ… |
| P3-3 · Redis token-bucket rate limiting | `feature/rate-limit-redis` | Completed âœ… |
| P3-4 · Audit middleware and middleware ordering | `feature/audit-middleware` | Completed âœ… |

---

## Phase 4 — Browse and Contract API

> Depends on: P2-2 and P3-1. Parallel with: Phases 5, 6, 7, 8, and 13.
> Merge order: P4-1 first (shared contract). P4-2 and P4-3 in parallel after it.

| Task | Branch | Status |
|------|--------|--------|
| P4-1 · API contract and frontend assumptions docs | `feature/api-contract-docs` | Completed âœ… |
| P4-2 · Browse routes (customers, incidents, decisions, graph entities) | `feature/api-browse-routes` | Completed âœ… |
| P4-3 · Research session status and workflow events API | `feature/api-research-status` | Completed âœ… |

---

## Phase 5 — LLM and Schema Foundation

> Depends on: P1-1. Parallel with: Phases 2, 3, 4.
> Merge order: P5-1 and P5-2 in parallel. P5-3 after both (it uses provider types).

| Task | Branch | Status |
|------|--------|--------|
| P5-1 · LLM provider abstraction with 8 providers (`get_llm` / `get_embedding_model`) | `feature/llm-provider` | Completed âœ… |
| P5-2 · Fake LLM and fake embedding provider for offline mode | `feature/fake-llm-provider` | Completed âœ… |
| P5-3 · `Evidence` schema, `ResearchState`, and shared Pydantic models | `feature/schemas-evidence-state` | Completed âœ… |

---

## Phase 6 — RAG Pipeline

> Depends on: P2-4 (seed data) and P5-3 (schemas). Parallel with: Phases 3, 4, 7, 8.
> Merge order: P6-1 first. P6-2 and P6-3 in parallel. P6-4 after P6-2. P6-5 after P6-3.

| Task | Branch | Status |
|------|--------|--------|
| P6-1 · Document parsing and chunking (`rag/ingest.py`) | `feature/rag-chunking` | Completed ✅ |
| P6-2 · Vector store protocol and in-memory adapter (`rag/vector_store.py`) | `feature/rag-vector-store` | Completed ✅ |
| P6-3 · Graph store protocol, in-memory adapter, and typed traversals (`rag/graph_store.py`) | `feature/rag-graph-store` | Completed ✅ |
| P6-4 · Hybrid retriever — semantic + BM25 + RRF + rerank (`rag/retriever.py`) | `feature/rag-hybrid-retriever` | Completed ✅ |
| P6-5 · SQL retrieval with templates and `validate_sql()` (`rag/sql_retrieval.py`) | `feature/rag-sql-retrieval` | Completed ✅ |

---

## Phase 7 — Guardrails and Safety

> Depends on: P5-3 (schemas). Parallel with: Phases 6, 8.
> Merge order: all four branches can be open together — they live in separate modules.

| Task | Branch | Status |
|------|--------|--------|
| P7-1 · SQL injection validator and read-only allowlist | `feature/guardrail-sql-validator` | Pending ❌ |
| P7-2 · Prompt injection detection, wrapping, and flagging (`guardrails.py`) | `feature/guardrail-injection` | Pending ❌ |
| P7-3 · Customer output validation and safety preamble | `feature/guardrail-output-validation` | Pending ❌ |
| P7-4 · Secret scrubbing from evidence and responses | `feature/guardrail-secret-scrub` | Pending ❌ |

---

## Phase 8 — Memory

> Depends on: P2-2 (repository layer) and P7-4 (secret scrub). Parallel with: Phase 6, 7.
> Merge order: P8-1 and P8-2 in parallel. P8-3 after both.

| Task | Branch | Status |
|------|--------|--------|
| P8-1 · Short-term Redis conversation memory | `feature/memory-short-term` | Pending ❌ |
| P8-2 · Long-term persistent session memory | `feature/memory-long-term` | Pending ❌ |
| P8-3 · Four-scope memory service (`memory/memory_service.py`) | `feature/memory-service` | Pending ❌ |

---

## Phase 9 — Deterministic Rules and Specialist Agents

> Depends on: Phases 5, 6, 7. Parallel with: Phase 8.
> Merge order: P9-1 first (rules underpin all agents). P9-2, P9-3, and P9-4 in parallel after it.

| Task | Branch | Status |
|------|--------|--------|
| P9-1 · Deterministic analysis, decomposition and routing rules (`agents/rules.py`) | `feature/agent-rules` | Pending ❌ |
| P9-2 · SQL agent — validated query execution (`agents/nodes/`) | `feature/agent-sql` | Pending ❌ |
| P9-3 · Graph agent — typed Cypher traversals | `feature/agent-graph` | Pending ❌ |
| P9-4 · Integration protocols and mock adapters (`integrations/protocols.py`) | `feature/integrations-protocols` | Pending ❌ |

---

## Phase 10 — Research Workflow Nodes

> Depends on: Phases 8 and 9. Unblocks: Phase 11.
> Merge order: P10-1 and P10-2 in parallel first. P10-3 after both. P10-4, P10-5, P10-6 in sequence after P10-3.

| Task | Branch | Status |
|------|--------|--------|
| P10-1 · Analyze query node — intent, entities, time range, flags | `feature/nodes-analyze-query` | Pending ❌ |
| P10-2 · Assess complexity node (`simple / moderate / complex`) | `feature/nodes-assess-complexity` | Pending ❌ |
| P10-3 · Decompose node — â‰¤ `MAX_SUBQUESTIONS` sub-questions | `feature/nodes-decompose` | Pending ❌ |
| P10-4 · Route retrieval node — one strategy per sub-question | `feature/nodes-route-retrieval` | Pending ❌ |
| P10-5 · Retrieval orchestration and collect evidence node (merge, dedupe, id) | `feature/nodes-retrieval-collect` | Pending ❌ |
| P10-6 · Check missing evidence and bounded corrective retrieval nodes | `feature/nodes-corrective-retrieval` | Pending ❌ |
| P10-7 · Verify evidence node — claim-against-evidence check | `feature/nodes-verify-evidence` | Pending ❌ |
| P10-8 · Synthesize answer node — `[n]` citation markers | `feature/nodes-synthesize-answer` | Pending ❌ |
| P10-9 · Verify citations node — every `[n]` resolves | `feature/nodes-verify-citations` | Pending ❌ |

---

## Phase 11 — Graph Orchestration and Research Service

> Depends on: Phase 10. Unblocks: Phase 14.
> Merge order: P11-1 first. P11-2 and P11-3 in parallel. P11-4 last (it wires service + background task).

| Task | Branch | Status |
|------|--------|--------|
| P11-1 · LangGraph `ResearchState` and in-memory checkpointer | `feature/graph-state-checkpointer` | Pending ❌ |
| P11-2 · Graph wiring — `GRAPH_NODES`, `GRAPH_EDGES`, `build_graph()` (`agents/graph.py`) | `feature/graph-wiring` | Pending ❌ |
| P11-3 · Observability tracer and workflow events persistence | `feature/graph-tracer-events` | Pending ❌ |
| P11-4 · Research service with background task, `_persist`, and 202 polling contract | `feature/research-service-background` | Pending ❌ |

---

## Phase 12 — Document Management and Approval Gate

> Depends on: P2-2 and P3-1. Parallel with: Phases 5â€“11.
> Merge order: P12-1 and P12-2 in parallel. P12-3 after both.

| Task | Branch | Status |
|------|--------|--------|
| P12-1 · Document upload API — validation, extension allowlist, size limit | `feature/api-documents-upload` | Pending ❌ |
| P12-2 · Approval service — approval requests, decide, and status | `feature/approval-service` | Pending ❌ |
| P12-3 · Document delete approval gate and admin approve/reject routes | `feature/api-documents-approval` | Pending ❌ |

---

## Phase 13 — Frontend Research Console

> Depends on: P4-1 (API contract) and P3-2 (auth routes). Parallel with: Phases 5â€“12.
> Merge order: P13-1 and P13-2 in parallel. P13-3 after both. P13-4 and P13-5 in parallel after P13-3.

| Task | Branch | Status |
|------|--------|--------|
| P13-1 · Next.js 15 app shell and navigation layout | `feature/frontend-app-shell` | Pending ❌ |
| P13-2 · Typed API client (`/api/v1` wrappers) | `feature/frontend-api-client` | Pending ❌ |
| P13-3 · Login page and role-aware layout | `feature/frontend-auth-layout` | Pending ❌ |
| P13-4 · Search page and research session detail with live polling (`/search`, `/research/[id]`) | `feature/frontend-research-pages` | Pending ❌ |
| P13-5 · Knowledge graph browser and documents management pages | `feature/frontend-graph-documents` | Pending ❌ |

---

## Phase 14 — Evaluation and Delivery

> Depends on: Phase 11 (complete workflow) and Phase 12 (full backend). Image and Terraform files do not import the graph.
> Merge order: P14-1 first. P14-2 and P14-3 in sequence after it. P14-4 and P14-5 in parallel once the app boots.

| Task | Branch | Status |
|------|--------|--------|
| P14-1 · Evaluation dataset (`tests/evaluation/datasets/eval_cases.json`) | `feature/eval-dataset` | Pending ❌ |
| P14-2 · Evaluation script and six metrics (`tests/evaluation/evaluate.py`) | `feature/eval-script-metrics` | Pending ❌ |
| P14-3 · CI thresholds and `test_evaluation.py` (thresholds below observed scores) | `feature/eval-ci-thresholds` | Pending ❌ |
| P14-4 · Backend and frontend Dockerfiles and Compose stack | `feature/docker-compose` | Pending ❌ |
| P14-5 · Terraform scaffolds and GitHub Actions CI | `feature/delivery-terraform-ci` | Pending ❌ |

---

## Dependency overview

```text
P1 Runtime Skeleton
  â””â”€â–º P2 Persistence & Seed Data
        â”œâ”€â–º P3 Identity & Guards â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
        â”‚     â”œâ”€â–º P4 Browse & Contract API â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”‚
        â”‚     â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”   â”‚ â”‚
        â”œâ”€â–º P5 LLM & Schemas â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”    â”‚   â”‚ â”‚
        â”‚     â””â”€â–º P6 RAG Pipeline â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”  â”‚    â”‚   â”‚ â”‚
        â”‚           â””â”€â–º P9 Rules & Agents â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”   â”‚  â”‚    â”‚   â”‚ â”‚
        â”œâ”€â–º P7 Guardrails & Safety â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤   â”‚  â”‚    â”‚   â”‚ â”‚
        â”‚     â””â”€â–º P8 Memory â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤   â”‚  â”‚    â”‚   â”‚ â”‚
        â”‚                                            â””â”€â–º P10 Workflow Nodes
        â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â–º P11 Graph & Research Service
                                                                 â”‚   â”‚ â”‚
                                                      P12 Docs & Approval â”€â”˜ â”‚
                                                      P13 Frontend Console â”€â”€â”€â”˜
                                                            â””â”€â–º P14 Eval & Delivery
```

Phases 5, 6, 7, 8, 12, and 13 can all proceed in parallel once Phase 2 and Phase 3 have merged. Phase 13 only needs the API contract (P4-1) and demo auth (P3-2). Phase 14 is the final join: it needs the complete backend workflow (Phase 11) and full app (Phase 12).

---

## Progress summary

| Phase | Name | Tasks | Completed |
|-------|------|-------|-----------|
| 1 | Runtime skeleton | 4 | 4 |
| 2 | Persistence and seed data | 4 | 4 |
| 3 | Identity and request guards | 4 | 4 |
| 4 | Browse and contract API | 3 | 3 |
| 5 | LLM and schema foundation | 3 | 3 |
| 6 | RAG pipeline | 5 | 5 |
| 7 | Guardrails and safety | 4 | 0 |
| 8 | Memory | 3 | 0 |
| 9 | Deterministic rules and specialist agents | 4 | 0 |
| 10 | Research workflow nodes | 9 | 0 |
| 11 | Graph orchestration and research service | 4 | 0 |
| 12 | Document management and approval gate | 3 | 0 |
| 13 | Frontend research console | 5 | 0 |
| 14 | Evaluation and delivery | 5 | 0 |
| **Total** | | **60** | **23** |
