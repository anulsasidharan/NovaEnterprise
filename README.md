# Project 2 – Enterprise Knowledge & Decision Intelligence Platform (NovaEnterprise)

An enterprise research assistant that answers relationship-heavy, multi-step questions by combining
**Vector RAG + Graph RAG + SQL + agents + memory**, with every step inspectable (decomposition, strategies,
SQL, Cypher, evidence, verification, citations) and no hidden chain-of-thought.

```text
Which customers were impacted by the Payments API last quarter, what incidents occurred,
which teams own those services, and what decisions were taken to prevent recurrence?
```

That question is answered by four sub-questions routed to three retrieval systems:

| Sub-question | Strategy | Source |
|---|---|---|
| Which customers were impacted…? | graph | Neo4j: `(Service)<-[:AFFECTED]-(Incident)-[:IMPACTED]->(Customer)` |
| What incidents occurred…? | sql | PostgreSQL/SQLite: `incidents` joined to `services`, filtered by quarter |
| Which teams own those services? | graph | `(Service)-[:OWNED_BY]->(Team)` |
| What decisions were taken…? | hybrid | Qdrant: postmortems + ADRs · graph: `(Decision)-[:ADDRESSES]->(Incident)` |

## Quickstart (offline, no API keys)

```bash
cp .env.example .env
make setup                 # uv sync: .venv from uv.lock (install uv: https://docs.astral.sh/uv/)
make seed                  # customers, teams, services, incidents, decisions, tickets, org memory
make seed-graph            # knowledge graph (in memory by default) + database/neo4j/seed.cypher
make ingest                # parse -> chunk -> entities -> relationships -> embeddings
make demo                  # run the canonical question in the terminal
make backend               # http://localhost:8001/docs
make frontend              # http://localhost:3001   (cd frontend && npm install first)
make test                  # pytest: unit, api, rag, agents, workflow, evaluation, deployment
```

Docker (adds real Qdrant, Redis and Neo4j): `docker compose up --build` → frontend :3001, backend :8001,
Neo4j browser :7474 (`neo4j` / `password`), Qdrant :6333.

## Architecture

```text
Next.js (frontend/)  ──HTTP──▶  FastAPI (backend/app)  ──▶  LangGraph research workflow (agents/)
                                     │                           │
                     ┌───────────────┼───────────────┐           ├─ Research Supervisor (analyze, complexity, route)
                     ▼               ▼               ▼           ├─ Research Agent (decomposition)
             PostgreSQL/SQLite    Qdrant/memory    Neo4j/memory  ├─ Document + Vector Retrieval Agents (hybrid RAG)
             (SQL retrieval)      (vector RAG)     (graph RAG)   ├─ SQL Agent (validated read-only SELECT)
                     ▲                                            ├─ Graph Agent (typed Cypher traversals)
             rag/ingest.py: parse → chunk → entities → relations  ├─ Evidence Verification Agent
                                                                  └─ Answer Synthesis Agent (citations [n])
             Redis: conversation memory, retrieval cache, rate limit
```

LangGraph: `analyze_query → assess_complexity → decompose → route_retrieval → (vector | sql | graph)* →
collect_evidence → check_missing_evidence → (corrective_retrieval → collect_evidence)? → verify_evidence →
synthesize_answer → verify_citations → END`.

## Folder map

| Folder | Contents |
|---|---|
| `backend/app` | FastAPI: `api/` routers, `core/` (config, llm, security, guardrails, observability), `models/`, `repositories/`, `services/`, `tools/` |
| `agents/` | `state.py`, `graph.py`, `rules.py`, `nodes/` (one per LangGraph node), `specialists/` (8 agents), `prompts.py` |
| `rag/` | `parsing`, `chunking`, `entity_extraction`, `relationship_extraction`, `vector_store` (Qdrant/memory), `graph_store` (Neo4j/memory), `graph_seed`, `retriever` (hybrid/RRF/rerank/multi-query), `sql_retrieval` (validator + templates), `time_ranges`, `ingest` |
| `memory/` | `short_term` (Redis), `user_memory` (DB), `memory_service` (user / conversation / organizational / previous research) |
| `integrations/` | Protocols + mock adapters, `mcp/` server + client example |
| `database/` | `schema.sql`, `seed.sql`, `rls_policies.sql` (Supabase), `neo4j/` seed + README |
| `sample_data/` | NovaEnterprise records + 15 documents (incl. one prompt-injection sample that is flagged) |
| `scripts/` | `seed.py`, `seed_graph.py`, `ingest.py`, `run_demo.py`, `smoke_test.py` |
| `tests/` | unit, api, rag, agents, workflow, evaluation (harness + dataset), deployment |
| `deployment/` | docker, aws, azure, gcp, kubernetes, scripts |
| `docs/` | `00-problem.md` … `17-agentic-devops.md`, `MENTOR_GUIDE.md`, `API_CONTRACT.md` |

## Security & guardrails

JWT auth (demo login or Supabase JWT), RBAC (`admin` / `analyst` / `viewer`), rate limiting, request ids, audit
log, file validation on upload, prompt-injection scanning (documents and questions are wrapped as untrusted
data), read-only SQL validator (allowlisted tables, single SELECT, forced LIMIT), read-only Cypher validator,
approval gates for document deletion / full reindex / graph mutation.

## Environment variables

See `.env.example`. Notable: `GRAPH_STORE=memory|neo4j`, `VECTOR_STORE=memory|qdrant`, `LLM_PROVIDER`,
`MAX_SUBQUESTIONS`, `MAX_CORRECTIVE_ROUNDS`, `HYBRID_ALPHA`, `SQL_ROW_LIMIT`.

## Troubleshooting

* `graph_store: error` in `/health/ready` → Neo4j not reachable; set `GRAPH_STORE=memory` or start `docker compose up -d neo4j`.
* Fake provider answers look like outlines: that is expected offline; set `LLM_PROVIDER=openai|anthropic|…` for prose.
* Windows: set `PYTHONPATH=.;backend` (semicolon) when running scripts outside `make`.
