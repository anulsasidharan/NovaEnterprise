# 08 – LangGraph: State, 13 Nodes, Dynamic Routing, Bounded Loops

## What are we building?

The orchestration layer in `agents/graph.py`: a `StateGraph` over `ResearchState` with 13 nodes, a
**dynamic retrieval router** and a **bounded corrective loop**.

## Why?

The set of retrieval steps is not known until the question has been decomposed. That rules out a fixed
chain and calls for a graph whose next node is computed from state. And any loop in an agent must have a
counter, or it will not terminate.

## Which concept does it teach?

Typed state with reducers, partial updates, conditional edges as ordinary Python functions, dynamic
fan-out over a work queue, and loop termination.

---

## 1. The graph

```text
START
 ↓
analyze_query            Supervisor: intent, entities, time range, injection scan
 ↓
assess_complexity        Supervisor + rules  → simple | moderate | complex
 ↓
decompose                Research Agent → ≤ MAX_SUBQUESTIONS sub-questions, one strategy each
 ↓
route_retrieval ──┬── vector_retrieval ──┐
                  ├── sql_retrieval ─────┤ (each retrieval node routes to the next queued one)
                  └── graph_retrieval ───┘
 ↓
collect_evidence         merge + dedupe evidence from all three paths
 ↓
check_missing_evidence
 ├── missing & rounds left → corrective_retrieval → collect_evidence
 └── otherwise
 ↓
verify_evidence          Evidence Verification Agent (claim × evidence)
 ↓
synthesize_answer        Answer Synthesis Agent (text with [n] markers + citations)
 ↓
verify_citations         every [n] must resolve to real evidence
 ↓
END
```

Node ids – these are exactly the values in `completed_nodes` and `current_node`, the ids in
`GET /api/v1/agents`, and the steps the UI renders (`docs/FRONTEND_ASSUMPTIONS.md` item 1):

```text
analyze_query, assess_complexity, decompose, route_retrieval, vector_retrieval, sql_retrieval,
graph_retrieval, collect_evidence, check_missing_evidence, corrective_retrieval, verify_evidence,
synthesize_answer, verify_citations
```

`tests/workflow/test_graph.py::test_graph_shape_matches_frontend_assumptions` asserts
`[n for n, _ in GRAPH_NODES] == EXPECTED_NODE_IDS == NODE_ORDER`, so the graph, the state module and the
frontend cannot drift apart silently.

## 2. State (`agents/state.py`)

```python
class ResearchState(TypedDict, total=False):
    session_id: str
    user_id: str
    conversation_id: str | None
    question: str
    options: dict
    injection_scan: dict
    analysis: dict | None
    time_range: dict | None
    complexity: str | None
    complexity_reason: str | None
    subquestions: list[dict]
    retrieval_plan: dict | None
    retrieval_queue: list[str]
    sql_queries: list
    graph_queries: list
    vector_evidence: list
    sql_evidence: list
    graph_evidence: list
    evidence: list
    strategies_used: list[str]
    corrective_rounds: int
    missing_evidence: list[str]
    verification: dict | None
    answer: dict | None
    citation_check: dict | None
    memory_used: dict
    errors: Annotated[list[str], operator.add]  # reducer: append
    completed_nodes: Annotated[list[str], operator.add]  # reducer: append
    token_usage: Annotated[dict, merge_usage]  # reducer: sum tokens + cost
    current_node: str | None
    status: str
    started_at: str
    finished_at: str | None
    duration_ms: int | None
```

Every node returns a **partial** dict; LangGraph merges it. Only three fields accumulate, and they do so
through explicit reducers. `to_session_dict()` projects the state onto the API's `ResearchSession`.

## 3. Dynamic routing – the interesting part

`route_retrieval` does not branch three ways once. It builds a **queue** of retrieval nodes from the
plan, and every retrieval node then asks the same question: "what is next?"

```python
# agents/nodes/route_retrieval.py
def next_retrieval_node(state: dict[str, Any]) -> str:
    """Conditional edge: run the next queued retrieval node, else collect evidence."""
    queue = state.get("retrieval_queue") or []
    return queue[0] if queue else "collect_evidence"
```

```python
# agents/graph.py - the same function on four different edges
graph.add_conditional_edges("route_retrieval", next_retrieval_node, RETRIEVAL_TARGETS)
graph.add_conditional_edges("vector_retrieval", next_retrieval_node, RETRIEVAL_TARGETS)
graph.add_conditional_edges("sql_retrieval", next_retrieval_node, RETRIEVAL_TARGETS)
graph.add_conditional_edges("graph_retrieval", next_retrieval_node, RETRIEVAL_TARGETS)
```

Each retrieval node pops itself off `retrieval_queue`. A question needing only documents visits
`vector_retrieval` and goes straight to `collect_evidence`; the canonical question visits all three. One
routing function, any combination.

## 4. The bounded corrective loop

```python
# agents/nodes/check_missing_evidence.py
covered = {(e.get("metadata") or {}).get("subquestion_id") for e in state.get("evidence") or []}
missing = [sq["text"] for sq in state.get("subquestions") or [] if sq["id"] not in covered]


def route_after_missing_check(state) -> str:
    if (
        state.get("missing_evidence")
        and int(state.get("corrective_rounds") or 0) < settings.max_corrective_rounds
    ):
        return "corrective_retrieval"
    return "verify_evidence"
```

Two conditions guard the back-edge: *is anything missing* **and** *is there budget left*
(`MAX_CORRECTIVE_ROUNDS`, default 1). `corrective_retrieval` increments the counter, so the loop is
guaranteed to end. If evidence is still missing afterwards the answer carries a caveat instead of an
invention.

## 5. Checkpointer

```python
_compiled = build_graph().compile(checkpointer=await get_checkpointer())
```

`agents/checkpointer.py` returns `InMemorySaver` when `CHECKPOINT_DB_PATH=:memory:` (tests) and
`AsyncSqliteSaver` on a file otherwise, so a run's state survives a restart and can be inspected.
Project 2 has no human-in-the-loop pause in the research graph – the checkpointer here buys
inspectability and the option of resuming a failed run. (Project 3 uses the same mechanism for
`interrupt()`-based approvals.)

`close_checkpointer()` is called from the app lifespan and from `scripts/run_demo.py`, because the
`aiosqlite` worker thread is non-daemon and would otherwise keep the process alive.

## Files to open

- `agents/graph.py` – `build_graph`, `GRAPH_NODES`, `GRAPH_EDGES`, `RETRIEVAL_TARGETS`
- `agents/state.py` – `ResearchState`, `NODE_ORDER`, `initial_state`, `to_session_dict`
- `agents/nodes/route_retrieval.py` – `next_retrieval_node`
- `agents/nodes/check_missing_evidence.py` – `route_after_missing_check`
- `agents/nodes/collect_evidence.py`, `corrective_retrieval.py`
- `agents/checkpointer.py`
- `tests/workflow/test_graph.py`

## Command to run

```bash
make demo                                                   # canonical question, all three strategies
make demo QUESTION="What is our data retention policy?"     # simple question, vector only
.venv/Scripts/python.exe -m pytest tests/workflow -q
```

## What students should observe

The canonical question visits all three retrieval nodes and skips `corrective_retrieval`:

```text
completed_nodes ['analyze_query', 'assess_complexity', 'decompose', 'route_retrieval', 'vector_retrieval',
 'sql_retrieval', 'graph_retrieval', 'collect_evidence', 'check_missing_evidence', 'verify_evidence',
 'synthesize_answer', 'verify_citations']
```

The simple question takes a much shorter path:

```text
=== ANALYSIS ===
complexity=simple  entities=[]
  sq1 [vector] What is our data retention policy?  (done)
=== STRATEGIES USED ===
   vector (corrective rounds: 0)
=== SQL QUERIES ===        (empty)
=== GRAPH QUERIES ===      (empty)
  status=completed citation_check={'total': 3, 'valid': 3, 'invalid': []} duration_ms=5502 tokens=544
```

And a question with an unanswerable clause triggers exactly one corrective round –
`test_corrective_retrieval_triggers_for_unanswerable_part` asserts `corrective_rounds == 1` for
*"…and what is the office parking policy for the Zurich campus?"*.

## Modification students can try

Set `MAX_CORRECTIVE_ROUNDS=0` in `.env` and re-run that test: it fails, because the loop is no longer
allowed to run. Set it to `3` and add a second unanswerable clause; watch `corrective_rounds` climb and
stop at the budget rather than at success.

Then add a node `summarise_for_email` between `verify_citations` and `END`: create
`agents/nodes/summarise_for_email.py`, register it in `build_graph`, add it to `GRAPH_NODES`/`GRAPH_EDGES`
and to `NODE_ORDER`, and watch `test_graph_shape_matches_frontend_assumptions` tell you to update the
frontend's `RESEARCH_NODES` too.

## Common errors

- Returning the *whole* state from a node instead of a partial update – reducer fields then double up.
- Putting large payloads (full document text) into a reducer field; state grows on every append.
- Forgetting to pop from `retrieval_queue` in a new retrieval node → infinite loop. The queue *is* the
  termination condition.
- A conditional edge returning a node name that is not in the mapping dict raises at run time; keep
  `RETRIEVAL_TARGETS` in sync.

## Production extension

Run the queued retrieval nodes concurrently instead of sequentially (they write to different state keys),
move to `langgraph-checkpoint-postgres` so any worker can resume any session, and expose
`graph.aget_state_history(config)` on the Agents page for time-travel debugging.
