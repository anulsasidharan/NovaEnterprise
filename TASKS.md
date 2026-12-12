# NovaEnterprise â€” Task Tracker


> Concise checklist for GitHub-visible progress.

> Full spec: `CLAUDE.md` Â· Problem: `docs/00-problem.md` Â· PRD: `docs/01-prd.md` Â· HLD: `docs/02-hld.md`


**Branch convention:** `feature/<repo-name>` (one feature branch per sub-task; open the PR against `main`)

**Status:** `Pending âŒ` Â· `Completed âœ…`


Sub-tasks in the same phase that do not share files can be open at the same time. Do not stack a branch on another feature branch. Merge the listed predecessor first when a row names one.


---


## Phase 1 â€” Runtime Skeleton


> Depends on: nothing. Unblocks: every later phase.

> Merge order: P1-1 first. P1-2 and P1-4 in parallel after it. P1-3 after P1-2.


| Task | Branch | Status |
|------|--------|--------|
| P1-1 Â· Settings, config, and JSON structured logging | `feature/backend-config-logging` | Completed âœ… |
| P1-2 Â· Health routes and request-id middleware | `feature/backend-health-request-id` | Completed âœ… |
| P1-3 Â· Offline pytest harness and conftest fixtures | `feature/test-harness-offline` | Completed âœ… |
| P1-4 Â· Makefile, `.env.example`, and project README | `feature/makefile-env-example` | Completed âœ… |


---


## Phase 2 â€” Persistence and Seed Data


> Depends on: P1-1. Unblocks: Phases 3, 4, 6, 7, and 8.

> Merge order: P2-1 first. P2-2 and P2-3 in parallel after it. P2-4 after P2-2 and P2-3.


| Task | Branch | Status |
|------|--------|--------|
| P2-1 Â· SQLAlchemy models, enums, and DB bootstrap | `feature/sqlalchemy-models` | Completed âœ… |
| P2-2 Â· Repository layer (research, document, graph, audit) | `feature/repository-layer` | Completed âœ… |
| P2-3 Â· Sample data files (teams, employees, services, customers, incidents, decisions, tickets) | `feature/sample-data-files` | Completed âœ… |
| P2-4 Â· Seed service and document ingest bootstrap | `feature/seed-service-bootstrap` | Completed âœ… |


---


## Phase 3 â€” Identity and Request Guards


> Depends on: P1-2 and P2-1. Unblocks: Phases 4, 12, and 13.

> Merge order: P3-1 and P3-3 in parallel. P3-2 after P3-1. P3-4 last (it owns middleware order).


| Task | Branch | Status |
|------|--------|--------|
| P3-1 Â· JWT auth and `require_role` RBAC | `feature/jwt-rbac` | Completed âœ… |
| P3-2 Â· Demo auth routes and role-scoped tokens | `feature/auth-demo-routes` | Completed âœ… |
| P3-3 Â· Redis token-bucket rate limiting | `feature/rate-limit-redis` | Completed âœ… |
| P3-4 Â· Audit middleware and middleware ordering | `feature/audit-middleware` | Completed âœ… |


---


## Phase 4 â€” Browse and Contract API


> Depends on: P2-2 and P3-1. Parallel with: Phases 5, 6, 7, 8, and 13.

> Merge order: P4-1 first (shared contract). P4-2 and P4-3 in parallel after it.


| Task | Branch | Status |
|------|--------|--------|
| P4-1 Â· API contract and frontend assumptions docs | `feature/api-contract-docs` | Completed âœ… |
| P4-2 Â· Browse routes (customers, incidents, decisions, graph entities) | `feature/api-browse-routes` | Completed âœ… |
| P4-3 Â· Research session status and workflow events API | `feature/api-research-status` | Completed âœ… |


---


## Phase 5 â€” LLM and Schema Foundation


> Depends on: P1-1. Parallel with: Phases 2, 3, 4.

> Merge order: P5-1 and P5-2 in parallel. P5-3 after both (it uses provider types).


| Task | Branch | Status |
|------|--------|--------|
| P5-1 Â· LLM provider abstraction with 8 providers (`get_llm` / `get_embedding_model`) | `feature/llm-provider` | Completed âœ… |
| P5-2 Â· Fake LLM and fake embedding provider for offline mode | `feature/fake-llm-provider` | Completed âœ… |
| P5-3 Â· `Evidence` schema, `ResearchState`, and shared Pydantic models | `feature/schemas-evidence-state` | Completed âœ… |


---


## Phase 6 â€” RAG Pipeline


> Depends on: P2-4 (seed data) and P5-3 (schemas). Parallel with: Phases 3, 4, 7, 8.

> Merge order: P6-1 first. P6-2 and P6-3 in parallel. P6-4 after P6-2. P6-5 after P6-3.


| Task | Branch | Status |
|------|--------|--------|
| P6-1 Â· Document parsing and chunking (`rag/ingest.py`) | `feature/rag-chunking` | Completed âœ… |
| P6-2 Â· Vector store protocol and in-memory adapter (`rag/vector_store.py`) | `feature/rag-vector-store` | Completed âœ… |
| P6-3 Â· Graph store protocol, in-memory adapter, and typed traversals (`rag/graph_store.py`) | `feature/rag-graph-store` | Completed âœ… |
| P6-4 Â· Hybrid retriever â€” semantic + BM25 + RRF + rerank (`rag/retriever.py`) | `feature/rag-hybrid-retriever` | Completed âœ… |
| P6-5 Â· SQL retrieval with templates and `validate_sql()` (`rag/sql_retrieval.py`) | `feature/rag-sql-retrieval` | Completed âœ… |


---


## Phase 7 â€” Guardrails and Safety


> Depends on: P5-3 (schemas). Parallel with: Phases 6, 8.

> Merge order: all four branches can be open together â€” they live in separate modules.


| Task | Branch | Status |
|------|--------|--------|
| P7-1 Â· SQL injection validator and read-only allowlist | `feature/guardrail-sql-validator` | Completed âœ… |
| P7-2 Â· Prompt injection detection, wrapping, and flagging (`guardrails.py`) | `feature/guardrail-injection` | Completed âœ… |
| P7-3 Â· Customer output validation and safety preamble | `feature/guardrail-output-validation` | Completed âœ… |
| P7-4 Â· Secret scrubbing from evidence and responses | `feature/guardrail-secret-scrub` | Completed âœ… |


---


## Phase 8 â€” Memory


> Depends on: P2-2 (repository layer) and P7-4 (secret scrub). Parallel with: Phase 6, 7.

> Merge order: P8-1 and P8-2 in parallel. P8-3 after both.


| Task | Branch | Status |
|------|--------|--------|
| P8-1 Â· Short-term Redis conversation memory | `feature/memory-short-term` | Completed âœ… |
| P8-2 Â· Long-term persistent session memory | `feature/memory-long-term` | Completed âœ… |
| P8-3 Â· Four-scope memory service (`memory/memory_service.py`) | `feature/memory-service` | Completed âœ… |


---


## Phase 9 â€” Deterministic Rules and Specialist Agents


> Depends on: Phases 5, 6, 7. Parallel with: Phase 8.

> Merge order: P9-1 first (rules underpin all agents). P9-2, P9-3, and P9-4 in parallel after it.


| Task | Branch | Status |
|------|--------|--------|
| P9-1 Â· Deterministic analysis, decomposition and routing rules (`agents/rules.py`) | `feature/agent-rules` | Completed âœ… |
| P9-2 Â· SQL agent â€” validated query execution (`agents/nodes/`) | `feature/agent-sql` | Completed âœ… |
| P9-3 Â· Graph agent â€” typed Cypher traversals | `feature/agent-graph` | Completed âœ… |
| P9-4 Â· Integration protocols and mock adapters (`integrations/protocols.py`) | `feature/integrations-protocols` | Completed âœ… |


---


## Phase 10 â€” Research Workflow Nodes


> Depends on: Phases 8 and 9. Unblocks: Phase 11.

> Merge order: P10-1 and P10-2 in parallel first. P10-3 after both. P10-4, P10-5, P10-6 in sequence after P10-3.


| Task | Branch | Status |
|------|--------|--------|
| P10-1 Â· Analyze query node â€” intent, entities, time range, flags | `feature/nodes-analyze-query` | Completed âœ… |
| P10-2 Â· Assess complexity node (`simple / moderate / complex`) | `feature/nodes-assess-complexity` | Completed âœ… |
| P10-3 Â· Decompose node â€” â‰¤ `MAX_SUBQUESTIONS` sub-questions | `feature/nodes-decompose` | Completed âœ… |
| P10-4 Â· Route retrieval node â€” one strategy per sub-question | `feature/nodes-route-retrieval` | Completed âœ… |
| P10-5 Â· Retrieval orchestration and collect evidence node (merge, dedupe, id) | `feature/nodes-retrieval-collect` | Completed âœ… |
| P10-6 Â· Check missing evidence and bounded corrective retrieval nodes | `feature/nodes-corrective-retrieval` | Completed âœ… |
| P10-7 Â· Verify evidence node â€” claim-against-evidence check | `feature/nodes-verify-evidence` | Completed âœ… |
| P10-8 Â· Synthesize answer node â€” `[n]` citation markers | `feature/nodes-synthesize-answer` | Completed âœ… |
| P10-9 Â· Verify citations node â€” every `[n]` resolves | `feature/nodes-verify-citations` | Completed âœ… |


---


## Phase 11 â€” Graph Orchestration and Research Service


> Depends on: Phase 10. Unblocks: Phase 14.

> Merge order: P11-1 first. P11-2 and P11-3 in parallel. P11-4 last (it wires service + background task).


| Task | Branch | Status |
|------|--------|--------|
| P11-1 Â· LangGraph `ResearchState` and in-memory checkpointer | `feature/graph-state-checkpointer` | Completed âœ… |
| P11-2 Â· Graph wiring â€” `GRAPH_NODES`, `GRAPH_EDGES`, `build_graph()` (`agents/graph.py`) | `feature/graph-wiring` | Completed âœ… |
| P11-3 Â· Observability tracer and workflow events persistence | `feature/graph-tracer-events` | Completed âœ… |
| P11-4 Â· Research service with background task, `_persist`, and 202 polling contract | `feature/research-service-background` | Completed âœ… |


---


## Phase 12 â€” Document Management and Approval Gate


> Depends on: P2-2 and P3-1. Parallel with: Phases 5â€“11.

> Merge order: P12-1 and P12-2 in parallel. P12-3 after both.


| Task | Branch | Status |
|------|--------|--------|
| P12-1 Â· Document upload API â€” validation, extension allowlist, size limit | `feature/api-documents-upload` | Completed âœ… |
| P12-2 Â· Approval service â€” approval requests, decide, and status | `feature/approval-service` | Completed âœ… |
| P12-3 Â· Document delete approval gate and admin approve/reject routes | `feature/api-documents-approval` | Completed âœ… |


---


## Phase 13 â€” Frontend Research Console


> Depends on: P4-1 (API contract) and P3-2 (auth routes). Parallel with: Phases 5â€“12.

> Merge order: P13-1 and P13-2 in parallel. P13-3 after both. P13-4 and P13-5 in parallel after P13-3.


| Task | Branch | Status |
|------|--------|--------|
| P13-1 Â· Next.js 15 app shell and navigation layout | `feature/frontend-app-shell` | Completed ✅ |
| P13-2 Â· Typed API client (`/api/v1` wrappers) | `feature/frontend-api-client` | Completed ✅ |
| P13-3 Â· Login page and role-aware layout | `feature/frontend-auth-layout` | Completed ✅ |
| P13-4 Â· Search page and research session detail with live polling (`/search`, `/research/[id]`) | `feature/frontend-research-pages` | Completed ✅ |
| P13-5 Â· Knowledge graph browser and documents management pages | `feature/frontend-graph-documents` | Completed ✅ |


---


## Phase 14 â€” Evaluation and Delivery


> Depends on: Phase 11 (complete workflow) and Phase 12 (full backend). Image and Terraform files do not import the graph.

> Merge order: P14-1 first. P14-2 and P14-3 in sequence after it. P14-4 and P14-5 in parallel once the app boots.


| Task | Branch | Status |
|------|--------|--------|
| P14-1 Â· Evaluation dataset (`tests/evaluation/datasets/eval_cases.json`) | `feature/eval-dataset` | Pending âŒ |
| P14-2 Â· Evaluation script and six metrics (`tests/evaluation/evaluate.py`) | `feature/eval-script-metrics` | Pending âŒ |
| P14-3 Â· CI thresholds and `test_evaluation.py` (thresholds below observed scores) | `feature/eval-ci-thresholds` | Pending âŒ |
| P14-4 Â· Backend and frontend Dockerfiles and Compose stack | `feature/docker-compose` | Pending âŒ |
| P14-5 Â· Terraform scaffolds and GitHub Actions CI | `feature/delivery-terraform-ci` | Pending âŒ |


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
| 7 | Guardrails and safety | 4 | 4 |
| 8 | Memory | 3 | 3 |
| 9 | Deterministic rules and specialist agents | 4 | 4 |
| 10 | Research workflow nodes | 9 | 9 |
| 11 | Graph orchestration and research service | 4 | 0 |
| 12 | Document management and approval gate | 3 | 3 |
| 13 | Frontend research console | 5 | 0 |
| 14 | Evaluation and delivery | 5 | 0 |
| **Total** | | **60** | **43** |



