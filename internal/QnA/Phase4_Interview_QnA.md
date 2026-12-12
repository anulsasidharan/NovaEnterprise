# Phase 4 — Interview Q&A

> All possible interview questions arising from Phase 4 (Browse and Contract API), with model
> answers. Questions are grouped by topic and difficulty. Use these to prepare for technical, design,
> and behavioural rounds.

---

## Section 1 · API Design and Contracts

---

**Q1. What is an API contract, and why did you write one before implementing the browse routes?**

**A.** An API contract is a formal written specification of every endpoint: its URL, HTTP method, required headers, request body shape, response body shape, and error codes.

We wrote `docs/API_CONTRACT.md` **before** implementing any browse routes for one reason: the Next.js frontend (Phase 13) needs to build its pages against *something*. Without a contract, the frontend team would either wait for the backend to be done (slow) or make up their own shapes (mismatched on integration).

API-first development means both teams can work in parallel. When they connect, the contract guarantees compatibility.

---

**Q2. What is the difference between `API_CONTRACT.md` and `FRONTEND_ASSUMPTIONS.md`?**

**A.**

| File | Answers |
|------|---------|
| `API_CONTRACT.md` | "What endpoints exist, what do I send, what do I get back?" |
| `FRONTEND_ASSUMPTIONS.md` | "What *extra* guarantees can the frontend rely on beyond the HTTP shape?" |

Examples from `FRONTEND_ASSUMPTIONS.md`:
- "Every response — including 4xx and 5xx — carries `X-Request-ID`." (The contract says the header exists; the assumption says it exists on *errors* too.)
- "The `status` field is exactly one of: `pending`, `running`, `completed`, `failed`. No other value will ever appear."
- "When status is `completed`, the `answer` field is never null."

These are testable promises. If the backend ever violates them, the frontend breaks in subtle ways. Writing them down makes them explicit and verifiable.

---

**Q3. What is offset pagination and how is it implemented in the browse routes?**

**A.** Offset pagination uses two parameters to select a "window" of results:
- `skip` — how many items to skip from the beginning (the offset)
- `limit` — how many items to return (the page size)

```python
items[skip : skip + limit]
```

Page 1: `skip=0&limit=10` → items 0–9
Page 2: `skip=10&limit=10` → items 10–19

The response always includes `total` (the full count), so the frontend can calculate how many pages exist and render a page indicator.

**Why not cursor pagination?** Offset pagination is simpler and sufficient for the data sizes in this application. Cursor pagination (using a `cursor` token pointing to the last seen item) handles large, frequently-updated datasets better but adds complexity that is not needed here.

---

**Q4. How do the browse route filters work, and why are they implemented as query parameters rather than POST body?**

**A.** Filters are query parameters (e.g., `?severity=P1&status=resolved`) because:

1. **Idempotency:** `GET` requests are read-only. The URL with its query parameters uniquely identifies the resource set. This allows caching, bookmarking, and sharing of filtered views.
2. **HTTP semantics:** Filters on a list resource are part of the resource identity (`/incidents?severity=P1` is "the set of P1 incidents"). A POST body would obscure the resource being requested.
3. **REST conventions:** `GET` with query params is the standard REST pattern for filtering and searching collections.

The implementation applies filters sequentially:

```python
items = _INCIDENTS
if service:
    items = [i for i in items if i.service.lower() == service.lower()]
if severity:
    items = [i for i in items if i.severity == severity]
```

Each filter narrows the previous result — an AND operation. When no filter is provided, all items are returned.

---

**Q5. The graph entity endpoint returns "direct neighbors only." Why is depth limited to 1?**

**A.** Returning the full graph (arbitrarily deep traversal) would:
1. Expose the entire graph database contents in a single request.
2. Be slow for highly connected nodes (the Payments API has 18 neighbors, each with their own neighbors, expanding exponentially).
3. Create a denial-of-service vector if someone requested depth 10 on a dense node.

The browse API's purpose is to **render an interactive graph browser** in the frontend. The user sees a node and its immediate connections. When they click a neighbor, the frontend makes another request for *that* node's neighbors. This lazy, one-hop-at-a-time approach scales correctly.

Deep multi-hop traversal (e.g., "find all customers affected by services owned by the Payments team") is performed by the **research workflow** (Phase 6/9), which uses typed Cypher traversals with explicit bounds — not the browse API.

---

## Section 2 · HTTP Status Codes and Async Patterns

---

**Q6. Why does `POST /api/v1/research` return 202 instead of 200 or 201?**

**A.**

| Code | Meaning | Why not here |
|------|---------|-------------|
| `200 OK` | Request completed synchronously | The workflow takes ~7 seconds — cannot block the request |
| `201 Created` | Resource created synchronously | The *answer* has not been created yet; only the session was created |
| `202 Accepted` | Request accepted; work is pending | Correct — the server accepted the question and will work on it |

202 is specifically designed for long-running operations where the result is not ready by the time the
response is sent. It is used by AWS S3 (multipart uploads), Stripe (some async payment flows), GitHub
Actions (workflow dispatch), and many other production APIs.

---

**Q7. Explain the 202-and-poll pattern. What are its advantages and disadvantages?**

**A.**

**How it works:**
1. Client sends `POST /api/v1/research {question}`.
2. Server creates a session, starts the workflow in a background task, returns `202 {session_id}` immediately.
3. Client polls `GET /api/v1/research/{session_id}` every 2 seconds.
4. When `status == "completed"`, the client displays the answer.

**Advantages:**
- The HTTP connection is not held open. No browser timeouts.
- The client can display intermediate progress (status: running, events list).
- If the client disconnects and reconnects (page refresh, mobile app), it can resume polling the same session.
- Multiple clients can watch the same session simultaneously.

**Disadvantages:**
- Polling creates N requests per session (3–4 polls for a 7-second workflow). Server must handle this gracefully.
- Two-second polling has two-second latency after completion. WebSockets or SSE (Server-Sent Events) would give real-time updates — a future improvement.
- More complex than a synchronous request-response.

**Why not WebSockets?** WebSockets add connection management complexity. Polling is simpler, well-understood, and sufficient at the expected request rate. If sub-second latency becomes important, the same session ID and events model works with SSE.

---

**Q8. What is a FastAPI BackgroundTask, and what are its limitations?**

**A.** `BackgroundTasks` is a FastAPI mechanism that schedules a function to run *after* the HTTP response is sent, inside the same process and event loop.

```python
@router.post("", status_code=202)
async def create_research_session(body: ..., background_tasks: BackgroundTasks, ...):
    background_tasks.add_task(_simulate_workflow, session_id)
    return ResearchSessionCreated(...)   # sent immediately
# _simulate_workflow() runs here, after the response is sent
```

**Limitations:**
- If the server process crashes or restarts, in-flight background tasks are lost. The session stays in `running` state forever (a "stuck session").
- Cannot distribute tasks to multiple workers (scales only with the web process).
- Blocking operations in the background task block the event loop for async FastAPI servers.

**Phase 4 uses it because** the goal is to establish the API contract, not production reliability. Phase 11 replaces the in-memory dict with database rows and the background task with a durable queue (Celery/SQS), making sessions recoverable across restarts.

---

**Q9. What is the status lifecycle for a research session? Can it go backwards?**

**A.** The status lifecycle is a **directed acyclic graph** (a one-way flow with no cycles):

```
pending → running → completed
                 ↘ failed
```

A session **cannot** go backwards (from `completed` back to `running`). Once a session reaches `completed` or `failed`, it is in a **terminal state** — no further transitions occur.

This is guaranteed by the in-memory stub (`_sessions[id] = session.model_copy(update={"status": "completed"})` only runs once). In Phase 11, the database row transition is enforced by the SQLAlchemy model's `SessionStatus` enum and the service layer, which only writes `completed` or `failed` once.

The frontend relies on this: it stops polling when it sees a terminal state. If the status could regress, the frontend would need to keep polling indefinitely.

---

**Q10. The session starts as `pending`. When does it become `running`?**

**A.** The transition from `pending` to `running` happens when the background task (`_simulate_workflow` / the LangGraph workflow in Phase 11) starts executing. Specifically:

1. `POST /api/v1/research` returns 202 with `status: pending`.
2. FastAPI sends the response.
3. The event loop starts the background task.
4. The first line of the task sets `status = "running"`.

There is a brief window (milliseconds) where `status == "pending"`. The frontend should handle both `pending` and `running` as "work in progress" states and keep polling.

---

## Section 3 · Pydantic Schemas

---

**Q11. What is a Pydantic schema, and why do the browse routes use them?**

**A.** A Pydantic `BaseModel` is a Python class that describes the shape of a piece of data. When a FastAPI route specifies a `response_model`, FastAPI:

1. **Validates** the returned data against the schema (raises an error if the shape is wrong).
2. **Serialises** the Python object to JSON automatically.
3. **Documents** the response shape in the auto-generated OpenAPI spec (`/docs`).

```python
class CustomerOut(BaseModel):
    id: str
    name: str
    tier: str            # enterprise | mid-market | smb
    industry: str
    contact_email: str
```

The result is that the API documentation at `http://localhost:8001/docs` is **always correct** — it cannot go out of date because it is generated from the same code that runs in production.

---

**Q12. What is the difference between `ResearchSessionCreate` and `ResearchSessionOut`?**

**A.**

| Schema | Used for | Fields |
|--------|----------|--------|
| `ResearchSessionCreate` | Request body — what the client sends | `question` (5–2000 chars) |
| `ResearchSessionOut` | Response body — what the server returns | `id`, `status`, `answer`, `strategies_used`, etc. |

Separating input and output schemas is a best practice because:
- The client should not be able to set fields like `id`, `status`, or `created_at` — these are server-generated.
- The server response may contain fields the client never sends (e.g., `verification_ratio`).
- Validation rules differ: `question` has a min/max length; `status` has an enum of allowed values.

Using one schema for both would either expose internal fields to the client or force the server to accept client-set fields, both of which are security/correctness problems.

---

**Q13. Why are all timestamps in the response schemas timezone-aware UTC?**

**A.** The `FRONTEND_ASSUMPTIONS.md` guarantees: "All timestamps are UTC, formatted as ISO-8601 strings."

The reasons:
1. **Unambiguity:** `2024-10-15T14:32:01Z` means one exact moment in time anywhere in the world. `2024-10-15T14:32:01` without a timezone is ambiguous — which timezone?
2. **Frontend conversion:** The browser converts UTC to the user's local timezone for display. If the server sent local time, the frontend would not know which offset to subtract.
3. **Database consistency:** SQLite and PostgreSQL both store timestamps in UTC by default. Converting at the application boundary ensures the database value and the API value represent the same moment.

In Python, `datetime.now(tz=timezone.utc)` creates a timezone-aware datetime. Pydantic serialises it as `"2024-10-15T14:32:01+00:00"` or `"2024-10-15T14:32:01Z"` — both valid ISO-8601.

---

## Section 4 · RBAC and Security

---

**Q14. Why can a viewer read research sessions but not create them?**

**A.** This is a deliberate RBAC decision. Research sessions are expensive operations:
- They call the LLM provider (cost per token).
- They run SQL queries and graph traversals.
- They consume rate-limit quota.

If viewers could create sessions, any user (including read-only service accounts or external partners) could exhaust the company's AI budget or database connection pool.

The rule: **creation is a privileged action**. Reading the results of work that an analyst started is a read operation — there is no cost or risk to sharing the output.

This maps to the enterprise principle: *read access is cheap; write access has consequences.*

---

**Q15. How is the RBAC check implemented in the browse routes?**

**A.** Using FastAPI's dependency injection system:

```python
@router.get("/customers", response_model=CustomerListOut)
async def list_customers(
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
    ...
):
```

`require_role("viewer", "analyst", "admin")` returns a FastAPI dependency that:
1. Extracts the `Authorization: Bearer <jwt>` header.
2. Verifies the JWT signature.
3. Reads the `role` claim from the payload.
4. Checks if the role has sufficient rank (viewer ≥ minimum rank).
5. Returns `TokenData(sub, role)` if OK.
6. Raises `HTTPException(403)` if the role is insufficient.
7. Raises `HTTPException(401)` if no token or invalid token.

The route handler receives `_user` (the verified identity) automatically — it never sees the raw JWT or needs to do its own security check. This is called **declarative security** — you declare who can call a route; you do not implement the check inline.

---

**Q16. What happens if a user submits a question longer than 2000 characters to `POST /api/v1/research`?**

**A.** Pydantic validates the request body before the route handler runs:

```python
class ResearchSessionCreate(BaseModel):
    question: str = Field(..., min_length=5, max_length=2000)
```

If `len(question) > 2000`, Pydantic raises a `ValidationError`, which FastAPI catches and returns as:

```
HTTP 422 Unprocessable Entity
{
  "detail": [
    {
      "loc": ["body", "question"],
      "msg": "String should have at most 2000 characters",
      "type": "string_too_long"
    }
  ]
}
```

This happens at the **framework layer** — no business logic code runs, no session is created, no AI
provider is called. The 2000-character limit prevents prompt injection attacks that could overwhelm
the LLM with a very long crafted input.

---

## Section 5 · Testing

---

**Q17. The browse tests use the same `client` fixture as the auth tests. How does that work?**

**A.** The `client` fixture is defined in `tests/conftest.py` as a **session-scoped** fixture:

```python
@pytest.fixture(scope="session")
def client(app):
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
```

A session-scoped fixture is created **once per test session** and shared across all tests. This means:
- The FastAPI application is started once.
- The same in-memory session store (`_sessions`, `_events`) is shared across all research tests in one test run.
- The in-memory browse data (`_CUSTOMERS`, etc.) is shared and read-only — no problem.

For research tests, this means that sessions created in one test are visible in another. This is intentional for `test_session_reaches_terminal_state` and `test_completed_session_has_answer`, which create a session and then read it back.

---

**Q18. How does `TestClient` handle `BackgroundTasks` in the Phase 4 research tests?**

**A.** Starlette's `TestClient` (which FastAPI uses) runs background tasks **synchronously** — in the same thread, before `client.post(...)` returns.

This means in tests:
```python
resp = client.post("/api/v1/research", json={"question": "..."})
# By the time this line runs, _simulate_workflow() has ALREADY completed
session_id = resp.json()["session_id"]
status = client.get(f"/api/v1/research/{session_id}").json()["status"]
# status may already be "completed" here
```

The test `test_session_reaches_terminal_state` polls up to 3 times with a 0.1s sleep between attempts to handle both the synchronous test client behaviour and the asynchronous production behaviour.

---

**Q19. How do the browse tests verify that RBAC is enforced?**

**A.** Each test group starts with an unauthenticated test:

```python
def test_customers_unauthenticated_401(client):
    resp = client.get("/api/v1/customers")
    assert resp.status_code == 401
```

Then a role-based test:

```python
def test_list_customers_viewer(client, viewer_token):
    resp = client.get("/api/v1/customers", headers={"Authorization": f"Bearer {viewer_token}"})
    assert resp.status_code == 200
```

And for analyst-only routes, an explicit 403 test:

```python
def test_post_research_viewer_403(client, viewer_token):
    resp = client.post("/api/v1/research", ..., headers={"Authorization": f"Bearer {viewer_token}"})
    assert resp.status_code == 403
```

This three-tier pattern (no token → 401, wrong role → 403, right role → 200) verifies the full RBAC
chain on every protected route.

---

## Section 6 · Design Decisions and Trade-offs

---

**Q20. The browse routes use in-memory data instead of the database. Is that production-ready?**

**A.** No, and it is not intended to be. Phase 4 is about establishing the **API contract and routing structure**. The in-memory lists serve the NovaEnterprise seed data accurately (10 customers, 12 incidents, 8 ADRs) so the frontend team can build their pages with real-looking data.

When Phase 2's repository layer is fully integrated:
- The route handlers call `customer_repo.list(skip, limit, tier=tier)` instead of filtering in-memory lists.
- The HTTP shape, the RBAC enforcement, the pagination parameters, and the filter semantics remain unchanged.
- The tests continue to pass because they test the HTTP contract, not the data source.

This is the **adapter pattern**: the route is a stable interface; the data source is a swappable implementation.

---

**Q21. Why is the events endpoint a separate route instead of embedding events in the session response?**

**A.** There are two considerations:

**Payload size:** A research session can have 11+ events, each with a payload dict. Including them in every `GET /api/v1/research/{id}` response would increase the polling payload by 10–50x. The frontend polls every 2 seconds and only needs `status` and `answer` for the progress bar. It requests events once, when the session completes.

**Separation of concerns:** The session resource (`status`, `answer`, `evidence_count`) is the *result*. The events resource (`node_name`, `duration_ms`, `payload`) is the *execution trace*. These serve different purposes — the analyst checks the result to trust the answer, and reviews the events to understand the process. Separating them maps to the REST principle: each URL identifies a distinct resource.

---

**Q22. What would you change about Phase 4 if you were building a production system today?**

**A.** Several things:

1. **WebSockets or Server-Sent Events (SSE) for real-time updates.** Polling every 2 seconds works, but SSE would push events to the frontend as they happen, reducing latency and server load.

2. **Cursor-based pagination instead of offset.** Offset pagination can skip items or return duplicates if the data changes between pages. A cursor (an opaque token encoding the last seen item) is more correct for large, changing datasets.

3. **OpenAPI schema validation in CI.** Generate the OpenAPI JSON from the FastAPI app and check it into version control. When a route changes shape, CI fails — the contract change is an explicit decision, not an accident.

4. **Rate limiting per route, not just per client.** The browse routes are cheap (in-memory data). The research route is expensive (triggers an AI workflow). They should have different rate limits rather than sharing the global 120/minute budget.

5. **Database-backed sessions from day one.** The in-memory session store is fine for Phase 4 but cannot survive a server restart. This is acceptable for development but should be flagged clearly in code comments (which it is — "Phase 11 replaces with DB-backed service").
