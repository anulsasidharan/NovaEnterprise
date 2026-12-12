# Phase 11 — Interview Q&A: Graph Orchestration and Research Service

> All possible interview questions about Phase 11 (Graph Orchestration and Research Service).

---

## Conceptual / Design Questions

**Q1: What is LangGraph and why is it used instead of a plain function chain?**

A: LangGraph is a framework for building AI workflows as directed graphs with typed state.
Unlike a linear function chain, LangGraph provides:
- **Conditional edges**: "if sub-questions remain unanswered, loop back to corrective retrieval"
- **State management**: every node reads and returns a typed `ResearchState` dict; LangGraph merges partial updates automatically
- **Checkpointing**: state is saved after each node so workflows can be resumed or replayed
- **Back-edges**: the corrective loop is a backward edge — impossible in a linear chain without custom loop logic

For this platform, the corrective loop and conditional routing are the decisive reasons.

---

**Q2: What is the 202-and-poll HTTP contract and why does it matter?**

A: When a client sends `POST /api/v1/research`, the API returns HTTP 202 Accepted immediately
with a `session_id` and `status: "pending"`.  The actual research work runs in a FastAPI
`BackgroundTask` after the response is on the wire.

The client then polls `GET /api/v1/research/{id}` every 2 seconds until `status == "completed"`.

**Why this matters:**
- Research takes 5–30 seconds with real LLMs; HTTP connections time out in browsers around 60 seconds
- 202 keeps the HTTP round-trip fast (< 100ms) while the work runs in the background
- It is idempotent — the client can retry the GET poll without side effects
- Multiple clients can poll the same session ID concurrently

---

**Q3: Why run the workflow as a FastAPI BackgroundTask rather than a regular async function?**

A: `BackgroundTasks.add_task()` defers execution until *after* the response is sent.
This guarantees the 202 reaches the client before any workflow computation begins.

Alternatives considered:
- **Regular function call**: blocks the request handler; 202 is never sent before the work
- **asyncio.create_task**: runs concurrently but requires the graph to be async; LangGraph's `.invoke()` is synchronous
- **Celery / SQS worker**: correct for production but requires external infrastructure; BackgroundTask is offline-safe

For the offline demo and test suite, BackgroundTask is the right balance of simplicity and correctness.

---

**Q4: What does the `InMemoryCheckpointer` do and what problem does it solve?**

A: The checkpointer stores a snapshot of `ResearchState` after each node executes.
LangGraph calls `put(config, checkpoint)` automatically as it moves through the graph.

This solves two problems:
1. **Resume on failure**: if the process crashes after node 7, the graph can resume from that checkpoint instead of restarting from node 1
2. **Audit trail**: the full state at each step is preserved for debugging

The in-memory implementation keeps the system fully offline (no external database needed).
The production path would replace it with `langgraph-checkpoint-postgres`.

---

**Q5: What is the `WorkflowTracer` and why are events batched?**

A: `WorkflowTracer` wraps each node with a context manager that records:
- Node name
- Start and end timestamps
- Duration in milliseconds
- Any error that occurred

Events are collected in an in-memory list during `graph.invoke()`, then `flush_events()`
returns them all in one batch after the graph completes.

**Why batching?** The alternative — writing each event to the store immediately inside the
context manager — would require the tracer to hold a reference to the ResearchService,
creating a circular dependency.  Batching keeps the tracer independent (no imports from
the service layer) and avoids concurrent-write complexity.

---

**Q6: Why is ResearchService a separate class from the API layer?**

A: CLAUDE.md layer rules: `api/` owns HTTP shape; `services/` owns orchestration.
The service:
- Does not know what HTTP status codes are
- Can be called by tests without spinning up FastAPI
- Can be swapped for a database-backed implementation without changing any API code

This separation lets the service be tested synchronously (no TestClient needed) and
makes it easy to add a Celery worker in production: the worker just calls `svc.run_workflow()`.

---

**Q7: What is `GRAPH_NODES` and why is it the "source of truth"?**

A: `GRAPH_NODES` is a plain Python list of all 10 node names defined at module level in
`agents/graph.py`.  CLAUDE.md explicitly states: *"GRAPH_NODES is the source of truth for
the 13 nodes"* (13 is the full count including specialist helpers; the core pipeline nodes
are 10).

Any code that needs to enumerate node names (tests checking for missing nodes, the demo
printer) reads from this list rather than hard-coding names independently.  This prevents
the common bug where a node is renamed in one place but not another.

---

**Q8: What happens when a node raises an exception during `graph.invoke()`?**

A: Three things happen:
1. The `WorkflowTracer` context manager catches the exception, records `event.error = str(exc)`, then re-raises it
2. LangGraph propagates the exception out of `graph.invoke()`
3. `ResearchService.run_workflow()` catches it in its outer `try/except`, marks the session `status = "failed"`, and stores the error message as the answer

This is the **graceful degradation** guarantee (CLAUDE.md invariant 7): the workflow never
crashes the FastAPI process.  The session status accurately reflects what happened,
the client gets a `failed` status instead of a timeout, and the error is visible in the events log.

---

**Q9: How does the conditional edge work after `check_missing_evidence`?**

A: After `check_missing_evidence` runs, LangGraph calls the function `_route_after_check(state)`
to decide the next node.  The function checks two conditions:
- `state["_unanswered_ids"]` is non-empty (there are still unanswered sub-questions)
- `state["corrective_rounds"] < MAX_CORRECTIVE_ROUNDS` (we haven't hit the loop cap)

If BOTH are true: route to `corrective_retrieval`.
Otherwise: route to `verify_evidence` (skip the loop).

The `_unanswered_ids` key is an ephemeral routing signal — it is set by `check_missing_evidence`
and consumed by this edge function.  It is not in the public `ResearchState` schema.

---

**Q10: How does the system ensure it never loops forever?**

A: Three layers of protection:
1. `MAX_CORRECTIVE_ROUNDS` (default 1) caps the number of corrective loop passes. The conditional edge checks `corrective_rounds < max_rounds`.
2. `corrective_retrieval` increments `corrective_rounds` by 1 each time it runs.
3. After the maximum rounds, the conditional edge always routes to `verify_evidence` regardless of unanswered sub-questions.

This is CLAUDE.md invariant 3: *"The corrective loop stops after MAX_CORRECTIVE_ROUNDS. Agent loops must always end."*

---

## Technical Questions

**Q11: What is a TypedDict and why is ResearchState defined as one?**

A: `TypedDict` is a Python type hint for dictionaries with specific key-value types.
`ResearchState` uses it (not Pydantic `BaseModel`) because:
1. LangGraph's `StateGraph` requires a TypedDict for its state type
2. LangGraph's built-in JSON checkpointer knows how to serialize/deserialize TypedDicts
3. Each node can return a *partial* dict (only the keys it wrote) and LangGraph merges it automatically — Pydantic models would require full object construction

---

**Q12: Why does `get_research_service()` use `@lru_cache(maxsize=1)`?**

A: `@lru_cache(maxsize=1)` turns the function into a singleton factory.
The first call creates the `ResearchService` instance; every subsequent call
returns the same instance.

This matters because `_sessions` and `_events` are instance-level dicts.
If a new `ResearchService()` were created on every request, all sessions would
be lost between requests.  The cache ensures the in-memory store persists for
the lifetime of the process.

---

**Q13: What is the difference between `WorkflowEvent` and `WorkflowEventOut`?**

A: 
- `WorkflowEvent` (in `core/observability.py`): internal domain object created by the tracer.  Has plain Python attributes.
- `WorkflowEventOut` (in `schemas/research.py`): the Pydantic model serialized to JSON for the HTTP response at `GET /events`.

The separation follows CLAUDE.md's layer rules: `core/` does not import `schemas/`
and `schemas/` does not import `core/`.  `ResearchService._persist_events()` converts
between them.

---

**Q14: What does `model_copy(update=...)` do in `_persist()`?**

A: Pydantic v2's `model_copy(update={...})` creates a shallow copy of the model with
the specified fields replaced.  This is immutable-style mutation — the original session
object is not modified; a new one is stored.

It is used in preference to direct field assignment because Pydantic v2 models are
frozen by default when `model_config = ConfigDict(frozen=True)`.  Even when not frozen,
`model_copy` makes the update explicit and avoids accidental partial writes.

---

**Q15: How does `build_graph()` accept an optional `tracer` without coupling agents/graph.py to observability.py?**

A: The `tracer` parameter is typed as `Any` and checked with `if tracer is None`.
The `_wrap()` inner function only imports or uses the tracer's `.node()` method —
it never imports `WorkflowTracer` directly.

This means:
- `agents/graph.py` has no import of `backend/app/core/observability`
- The graph can be built and run with `tracer=None` (tests do this for simplicity)
- The tracer can be swapped for any object with a `.node()` context manager

---

**Q16: What is the `configurable.thread_id` in the LangGraph config and what is it set to?**

A: LangGraph uses `config["configurable"]["thread_id"]` as the namespace key for
checkpointing.  It is set to `session_id` so that each research session has its own
isolated checkpoint history.

```python
config = {"configurable": {"thread_id": session_id}}
final_state = graph.invoke(initial_state, config=config)
```

If two sessions used the same `thread_id`, their checkpoints would collide.
Using `session_id` (a UUID) guarantees isolation.

---

**Q17: How would you migrate from in-memory session storage to a database?**

A: Three targeted changes:
1. **Sessions**: Replace `self._sessions` dict with SQLAlchemy calls to a `research_sessions` table.  The `create_session()` and `_persist()` methods become SQL INSERT / UPDATE calls.
2. **Events**: Replace `self._events` dict with INSERT INTO `workflow_events` table.
3. **Checkpoints**: Replace `InMemoryCheckpointer` with `langgraph-checkpoint-postgres`.

The API layer does not change.  The service's public interface (`create_session`, `run_workflow`, `get_session`, `get_events`) does not change.  Only the internal storage mechanism changes — this is exactly what the service layer abstraction is for.

---

**Q18: How would you add streaming progress updates instead of polling?**

A: Replace the polling contract with Server-Sent Events (SSE):
1. The `WorkflowTracer` context manager posts to a Redis pub/sub channel after each node
2. A new `GET /api/v1/research/{id}/stream` endpoint subscribes to that channel and yields SSE events as a `StreamingResponse`
3. The frontend switches from `setInterval` polling to `EventSource`

The service layer would gain a `subscribe_events(session_id)` method.
The polling endpoint would stay as a fallback for clients that don't support SSE.
The graph and node code would not change at all — only the tracer's `__exit__` method would gain one additional side effect.

---

## System Design Questions

**Q19: How does Phase 11 demonstrate the "separation of concerns" principle?**

A: Four distinct layers, each with a single responsibility:
- `api/research.py`: HTTP parsing, auth, 202 response — knows nothing about LangGraph
- `services/research_service.py`: session lifecycle, background orchestration — knows nothing about HTTP
- `agents/graph.py`: graph structure and conditional routing — knows nothing about sessions
- `agents/nodes/`: individual workflow steps — know nothing about graphs or HTTP

Each layer can be tested independently.  The graph can be invoked in a test without FastAPI.
The service can be called without a TestClient.  The nodes can be unit-tested with a plain dict.

---

**Q20: What would you change about Phase 11 if you were building for production?**

A: Four changes:
1. **Persistent session store**: Replace in-memory dicts with PostgreSQL tables (via SQLAlchemy) so sessions survive server restarts
2. **Worker process**: Move `run_workflow()` to a Celery or Cloud Tasks worker so the FastAPI process is never blocked by long-running research
3. **Postgres checkpointer**: Replace `InMemoryCheckpointer` with `langgraph-checkpoint-postgres` for resumable workflows
4. **SSE or WebSockets**: Replace polling with server-sent events so the frontend gets instant updates instead of 2-second polling intervals

The interfaces (`ResearchService`, `build_graph`, the HTTP contract) would not change — only the backing infrastructure behind them.
