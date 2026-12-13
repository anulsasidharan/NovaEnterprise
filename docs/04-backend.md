# 04 – Backend: FastAPI, Layers, Security

## What are we building?

The FastAPI application in `backend/app/`: 39 routes across 8 router modules, three middlewares, JWT auth with
RBAC, and the service layer that drives the LangGraph workflow without blocking a request.

## Why?

An agent framework is only half a product. The other half is a boring, well-layered web application that
authenticates users, validates input, records an audit trail, and turns a multi-second AI workflow into an
API a browser can poll.

## Which concept does it teach?

Clean layering (`api → services → repositories → models`), background execution of long AI work, and
security that lives in one place instead of being sprinkled through handlers.

---

## 1. Layout

```text
backend/app/
├── main.py              app factory + lifespan (tables, seed, graph, ingest, shutdown)
├── api/                 HTTP only
│   ├── health.py        /health, /health/live, /health/ready
│   ├── auth.py          /auth/demo-login, /auth/me
│   ├── research.py      POST /research, GET /research, /{id}, /{id}/events, /{id}/feedback
│   ├── documents.py     list/detail/upload/reindex/delete
│   ├── graph.py         /graph/overview, /search, /node/{id}, POST /graph/query
│   ├── domain.py        customers, incidents, decisions, services, teams, projects
│   ├── dashboard.py     /dashboard/summary
│   ├── misc.py          /agents, /approvals, /audit, /settings, /mcp/tools, /memory/me
│   └── router.py        assembles them under /api/v1
├── core/                config, llm, database, redis, security, logging, guardrails, observability
├── middleware/          request id, rate limit, audit
├── models/entities.py   21 SQLAlchemy models
├── repositories/        documents.py, domain.py, research.py  (all SQL lives here)
├── schemas/             common.py, research.py  (Pydantic; also the LLM output schemas)
├── services/            research_service, document_service, approval_service, seed_service
└── tools/               policy.py, research_tools.py
```

The one rule that matters: **`app.core` never imports from `agents/`.** Agents may import core; the
reverse would be a cycle. `main.py` imports `agents.checkpointer` inside the lifespan function, not at
module level, for the same reason.

## 2. Lifespan: what happens on startup

```python
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    setup_logging()
    if configure_langsmith():
        logger.info("LangSmith tracing enabled (project=%s)", settings.langchain_project)
    from app.services.seed_service import bootstrap_demo_data

    await bootstrap_demo_data()  # create tables, seed records, build graph, ingest documents
    yield
    from agents.checkpointer import close_checkpointer

    await close_checkpointer()  # release the aiosqlite worker thread
```

`bootstrap_demo_data()` is idempotent: it logs `database already seeded (10 customers)` and skips.
Closing the checkpointer on shutdown matters – `aiosqlite` runs on a **non-daemon** thread, so a process
that never closes it will not exit.

## 3. Running the workflow without blocking

```python
# backend/app/api/research.py
@router.post("", response_model=ResearchStarted, status_code=202)
async def start(payload: ResearchRequest, background: BackgroundTasks, user=Depends(require_role("analyst"))):
    state = await research_service.create_session(...)  # row exists immediately
    background.add_task(research_service.start_research, state)
    return ResearchStarted(session_id=state["session_id"])
```

`research_service.start_research` streams the graph and calls `_persist(state)` after every node, so a
poll of `GET /api/v1/research/{id}` always reflects the last completed node. That is the whole progress
mechanism – no websockets, no queue, no shared memory.

## 4. Security

| Control | Implementation |
|---|---|
| JWT | `backend/app/core/security.py`, PyJWT `HS256`, `JWT_SECRET` (or `SUPABASE_JWT_SECRET`) |
| Demo login | `POST /api/v1/auth/demo-login` only when `DEMO_MODE=true`; roles `admin` / `analyst` / `viewer` |
| RBAC | `Depends(require_role("analyst"))` per route; `403` on insufficient role |
| Request id | `RequestIdMiddleware` sets `X-Request-ID`, exposed via CORS, bound to a `contextvar` so every log line carries it |
| Rate limit | `RateLimitMiddleware`, Redis counter, `RATE_LIMIT_PER_MINUTE`, returns `X-RateLimit-*` |
| Audit | `AuditMiddleware` writes mutating requests to `audit_logs` |
| Upload validation | extension allowlist + `MAX_UPLOAD_MB` in `api/documents.py` |
| Prompt injection | `core/guardrails.py`: `scan_for_injection`, `wrap_untrusted`, `redact_secrets` |
| Read-only data access | `validate_sql`, `validate_read_only_cypher` |
| Approval gate | `DELETE /documents/{id}` without `confirm=true` returns `202` + `approval_request_id` |

## 5. Error handling

Handlers raise `HTTPException`; anything unexpected is caught by the app-level handler and returned as
`{"detail": "internal server error"}` with a `500`, while the full traceback goes to the structured log
with the request id. The graph never propagates an exception to the API: a failing sub-question records
an error in `state["errors"]` and the session still completes.

## Files to open

- `backend/app/main.py`
- `backend/app/api/research.py` and `backend/app/services/research_service.py`
- `backend/app/core/security.py` – `create_token`, `require_role`, `DEMO_USERS`
- `backend/app/middleware/request_context.py`
- `backend/app/repositories/research.py`

## Command to run

```bash
make backend      # uvicorn on :8001 with reload
```

Then, in another terminal:

```bash
curl -s localhost:8001/health
TOKEN=$(curl -s -X POST localhost:8001/api/v1/auth/demo-login \
        -H 'Content-Type: application/json' \
        -d '{"email":"analyst@nova.demo","role":"analyst"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -s -X POST localhost:8001/api/v1/research -H "Authorization: Bearer $TOKEN" \
     -H 'Content-Type: application/json' \
     -d '{"question":"Which customers were impacted by the Payments API last quarter, what incidents occurred, which teams own those services, and what decisions were taken to prevent recurrence?"}'
```

## What students should observe

```text
{"status":"ok","service":"NovaEnterprise Intelligence Platform","version":"0.1.0","environment":"development"}
POST /research -> {"session_id":"0a77dece-1039-4dd6-9d2d-5993cdcdfa08","status":"running"}
```

The POST returns in milliseconds with `202`. Poll `GET /api/v1/research/<id>` a few times and watch
`completed_nodes` grow; after ~13 s:

```text
status completed | complexity complex | strategies ['graph', 'sql', 'vector'] | confidence 0.95
completed_nodes ['analyze_query', 'assess_complexity', 'decompose', 'route_retrieval', 'vector_retrieval',
 'sql_retrieval', 'graph_retrieval', 'collect_evidence', 'check_missing_evidence', 'verify_evidence',
 'synthesize_answer', 'verify_citations']
duration_ms 12720
```

Note `corrective_retrieval` is absent – it only appears when evidence is missing.

Open `http://localhost:8001/docs` for the generated OpenAPI page; every schema there comes from
`backend/app/schemas/`.

## Modification students can try

Add `GET /api/v1/incidents/{id}/timeline` returning the incident, its tickets and the decisions that
address it. Write the query in `repositories/domain.py`, the response model in `schemas/`, the route in
`api/domain.py`, and a test in `tests/api/test_api.py`. Notice you never touch `agents/` or `rag/`.

## Common errors

- `ModuleNotFoundError: No module named 'app'` → set `PYTHONPATH` to the project root **and** `backend`
  (on Git-Bash for Windows use `;` as the separator), or run through `make`, which does it for you.
- `403 Forbidden` on `POST /research` → you logged in as `viewer`.
- Changing `.env` with the server running → `get_settings()` is `lru_cache`d; restart.
- Two servers on port 8001 (a container plus a local uvicorn) returning different data; `docker ps` first.
- **Known bug:** `GET /api/v1/dashboard/summary` returns 500 once `workflow_events` rows exist, because
  `WorkflowEventOut` lacks `model_config = ConfigDict(from_attributes=True)` and the router passes ORM rows
  straight into the response model. It is a one-line fix and a good exercise: reproduce it by running a
  research session and then loading `/dashboard`.

## Production extension

Replace `demo-login` with Supabase Auth (the backend already verifies Supabase JWTs via
`SUPABASE_JWT_SECRET`), move rate limiting to the edge (ALB/WAF, API Management, Cloud Armor), and stream
progress with server-sent events instead of polling.
