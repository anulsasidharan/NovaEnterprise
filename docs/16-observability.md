# 16 – Observability: Events, Correlation Ids, Tokens and Cost

## What are we building?

Three layers of visibility: structured JSON logs with correlation ids, a `workflow_events` table written
by a `WorkflowTracer`, and optional LangSmith tracing – plus a clear rule about what is *not* exposed.

## Why?

When a research session returns a bad answer, "the LLM was wrong" is not a diagnosis. You need to see
which sub-questions were generated, which strategies ran, what SQL and Cypher executed, what evidence came
back, which claims failed verification, how long each node took and how many tokens it cost.

## Which concept does it teach?

Observability for AI systems: correlate everything by id, record decisions and evidence rather than
reasoning, and measure token cost per node the way you measure latency.

---

## 1. Structured logs

```python
# backend/app/core/logging.py
"""TEACHING POINT: logs are machine-readable JSON lines. Each line carries the
request_id and workflow_id from context variables, so one support ticket can be
traced across API, agents, tools and background tasks."""

request_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)
workflow_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("workflow_id", default=None)
```

Every line looks like this:

```json
{"ts": "2026-09-10T10:21:58", "level": "INFO", "logger": "rag.ingest",
 "message": "ingested documents: {'documents': 15, 'chunks': 69, 'entities': 152, 'relationships': 80, 'flagged': 1}",
 "request_id": null, "workflow_id": null}
```

`RequestIdMiddleware` sets `X-Request-ID` on the response (and honours an inbound one), so a browser
network tab, an application log and a cloud log entry can all be joined on the same value.

## 2. The workflow event stream

`WorkflowTracer` (`backend/app/core/observability.py`) is one context manager and two helpers:

```python
@asynccontextmanager
async def node(self, name: str):
    """`async with tracer.node("analyze_query"): ...` records start/finish/duration."""
    start = time.perf_counter()
    await self.record("node_started", f"{name} started", node=name)
    try:
        yield
    except Exception as exc:
        await self.record("error", f"{name} failed: {exc}", node=name, duration_ms=ms)
        raise
    await self.record("node_completed", f"{name} completed", node=name, duration_ms=ms)
```

Event types: `node_started`, `node_completed`, `llm_called`, `tool_called`, `retrieval`, `error`,
`workflow_completed`. A real slice of `workflow_events` for the canonical question:

```text
node_started   | analyze_query     | analyze_query started                                      | None
llm_called     | analyze_query     | LLM call (query analysis) - 316 tokens                     | 1
retrieval      | analyze_query     | Loaded memory: 0 user, 0 conversation, 3 organizational... | None
node_completed | analyze_query     | analyze_query completed                                    | 367
node_started   | assess_complexity | assess_complexity started                                  | None
llm_called     | assess_complexity | LLM call (complexity) - 297 tokens                         | 0
node_completed | assess_complexity | complexity=complex: 4 sub-questions spanning documents...  | None
node_completed | assess_complexity | assess_complexity completed                                | 296
```

Two properties worth noting:

- **Telemetry never breaks the workflow.** `record()` wraps its database write in `try/except` with the
  comment *"never let telemetry break the workflow"*.
- **Payloads are trimmed.** `_safe_payload` keeps them JSON-serialisable and small; messages are cut at
  2000 characters. Observability that grows without bound becomes an outage of its own.

`GET /api/v1/research/{id}/events` serves this stream to the expandable log on the research page.

## 3. Tokens and cost

`usage_from_message()` in `backend/app/core/llm.py` extracts prompt/completion tokens and multiplies by a
per-model price table to produce `estimated_cost_usd`. `merge_usage` is the state reducer, so the session
total accumulates automatically as nodes complete:

```python
token_usage: Annotated[dict[str, Any], merge_usage]
```

A completed canonical session reports:

```text
token_usage {'prompt_tokens': 373, 'completion_tokens': 240, 'total_tokens': 613, 'estimated_cost_usd': 0.0}
```

Zero cost because the fake provider is free. Switch `LLM_PROVIDER` to a real one and the same field starts
carrying real money – which is exactly why it is measured per session from day one.

## 4. LangSmith

```bash
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_...
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
# Either an agent address (local development)...
LANGSMITH_AGENT_ID=nova
LANGSMITH_AGENT_ENVIRONMENT=local
# ...or a project (what the cloud deployments use): LANGSMITH_PROJECT / LANGCHAIN_PROJECT
```

The legacy `LANGCHAIN_TRACING_V2` / `LANGCHAIN_API_KEY` / `LANGCHAIN_PROJECT` names still work.

`configure_langsmith()` runs in the app lifespan, copies these from `settings` into `os.environ` (the
SDK does not read `.env`) and logs `LangSmith tracing enabled (agent nova/local, …)`. When both
`LANGSMITH_AGENT_*` variables are set, traces go to that agent's environment and the project variables are
cleared: the SDK drops a run whose environment names both a project and an agent address. Agent addressing
is a beta LangSmith feature that must be enabled for the workspace.

No tracing code lives in the nodes: LangGraph traces the graph, every node and every LangChain model call
automatically. `research_service.start_research` only labels the root run `nova_research` with
`session_id`, `conversation_id` and `user_id` metadata, so a trace can be found from a research id.
The `workflow_events` table stays the source of truth for the product UI; LangSmith is the developer's
debugger.

## 5. What is deliberately NOT exposed

| Exposed | Not exposed |
|---|---|
| node transitions and durations | model chain-of-thought |
| the SQL and Cypher that ran, with row/path counts | raw prompts in the product UI |
| retrieved evidence with scores and locators | hidden intermediate deliberation |
| claim-by-claim verification results | anything the user is not allowed to see by role |
| token counts, estimated cost, errors | secrets (`redact_secrets` runs before storage) |

The rule: expose **decisions and evidence**, not reasoning. A student can audit every conclusion without
being shown a transcript of the model talking to itself.

## Files to open

- `backend/app/core/logging.py` – `JsonFormatter`, the context variables, `log_event`
- `backend/app/core/observability.py` – `WorkflowTracer`, `UsageAccumulator`, `merge_usage`, `_safe_payload`
- `backend/app/core/llm.py` – `usage_from_message`, `estimate_cost_usd`, `PRICE_PER_1M_TOKENS`
- `agents/nodes/common.py` – `tracer_for`, `record_llm`, `record_query`
- `backend/app/api/research.py` – the events endpoint

## Command to run

```bash
make demo                      # JSON log lines interleave with the demo output
# with the backend running:
curl -si localhost:8001/health | grep -i x-request-id
curl -s "localhost:8001/api/v1/research/$SID/events" -H "Authorization: Bearer $TOKEN" | python -m json.tool | head -40
```

## What students should observe

Every response carries a request id:

```text
x-request-id: 1b0f9d5e-6a1e-4a44-9f0b-6f9a5d1c2e77
```

and the event stream reconstructs the entire run: which node, how long, how many tokens, what it decided.
Compare the durations – `analyze_query` at 367 ms versus `assess_complexity` at 296 ms – and you can see
where a real provider's latency would land.

## Modification students can try

Add a `cost_guard` check in `agents/nodes/common.py` that aborts a session once
`token_usage["estimated_cost_usd"]` exceeds a configurable ceiling, records an `error` event and finishes
with `status="failed"`. Then write a test with a very low ceiling. You have just built a budget circuit
breaker.

## Common errors

- Logging the full prompt at INFO – it will contain untrusted document text and possibly secrets. Use `redact_secrets` and keep payloads small.
- Forgetting `Access-Control-Expose-Headers: X-Request-ID`; the browser then cannot read the header it was sent.
- Treating `estimated_cost_usd` as a bill. It is an estimate from a static price table, useful for trends and guards, not for accounting.
- Writing an event per retrieved chunk. Aggregate; one event per node plus one per query is enough.

## Production extension

Ship the JSON logs to CloudWatch / Log Analytics / Cloud Logging (the Terraform monitoring modules already
create the log groups and alerts), export node duration and token cost as metrics, alert on
`supported_ratio` dropping or `errors` rising, and sample full LangSmith traces rather than sending all of
them.
