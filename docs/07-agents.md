# 07 – The Eight Specialist Agents

## What are we building?

Eight small classes in `agents/specialists/`. Each has a name, a role, a description, a list of tools and
one job. None of them is a chat loop.

## Why?

"Multi-agent" often means several chatbots talking until they agree. Here it means **separation of
responsibility**: one component decides *what* to look up, others know *how* to look in one store, one
checks the result, one writes it down. Each is separately testable.

## Which concept does it teach?

Structured output as the contract between the model and the program, plus the pattern of putting a
deterministic rule layer under every LLM judgement so the system still works with `LLM_PROVIDER=fake`.

---

## 1. The roster

| Agent | File | Job | Structured output | Tools |
|---|---|---|---|---|
| `research_supervisor` | `research_supervisor.py` | analyse the question, judge complexity, plan strategies | `QueryAnalysis`, `ComplexityAssessment`, `RetrievalPlan` | – |
| `research_agent` | `research_agent.py` | split the question into sub-questions | `Decomposition` | – |
| `document_agent` | `vector_agents.py` | decide *what* to search for; pick document types | – (rules) | `rewrite_queries` |
| `vector_retrieval_agent` | `vector_agents.py` | run hybrid search over chunks | – (returns `Evidence`) | `search_documents` |
| `sql_agent` | `sql_agent.py` | produce and run one safe read-only `SELECT` | `GeneratedSql` | `run_sql_readonly` |
| `graph_agent` | `graph_agent.py` | pick and run a typed traversal | – (typed traversals) | `graph_traverse` |
| `evidence_verification_agent` | `verification_agent.py` | check every claim against cited evidence | `Verification` | – |
| `answer_synthesis_agent` | `synthesis_agent.py` | write the cited answer | `DraftAnswer` | – |

`GET /api/v1/agents` returns this table (plus run statistics) for the Agents page.

## 2. The shared call helper

Every LLM call goes through one function, so telemetry is uniform:

```python
# agents/specialists/base.py
async def call_structured[T: BaseModel](
    schema: type[T], system_prompt: str, user_prompt: str
) -> tuple[T, dict[str, Any], int]:
    """TEACHING POINT: structured output turns the model into a typed function.
    The Pydantic schema *is* the contract between the LLM and the rest of the app."""
    runnable = llm.with_structured_output(schema, include_raw=True)
```

It returns `(parsed, usage, duration_ms)` – the usage and duration are what the observability layer
records per node.

## 3. Structured output schemas

All defined in `backend/app/schemas/research.py`, which means the same class validates the LLM output
*and* serialises the API response. There is no translation layer to drift.

```python
class QueryAnalysis(BaseModel):
    intent: str = Field(description="What the user wants to learn, in one sentence")
    entities: list[EntityRef] = Field(default_factory=list, description="Named entities mentioned")
    time_range: str | None = Field(default=None, description="e.g. 'last quarter', 'Q2 2026' or null")
    requires_relationships: bool = Field(description="True if the question links entities to each other")
    requires_aggregation: bool = Field(description="True if counting/summing over records is needed")


class SubQuestionDraft(BaseModel):
    text: str
    strategy: Strategy = Field(
        description="vector for documents, sql for records/aggregation, graph for relationships"
    )


class GeneratedSql(BaseModel):
    sql: str = Field(description="One read-only SELECT statement")


class DraftAnswer(BaseModel):
    text: str = Field(description="The answer with [n] citation markers")
    confidence: float = Field(default=0.7, ge=0, le=1)
    caveats: list[str] = Field(default_factory=list)


class Verification(BaseModel):
    claims: list[Claim]  # {claim, supported, evidence_ids, note}
    supported_ratio: float
```

## 4. Rules under the model

Each agent pairs its LLM call with a deterministic rule in `agents/rules.py`, and the rule usually wins
when it is more conservative:

```python
# research_supervisor.assess_complexity
order = {"simple": 0, "moderate": 1, "complex": 2}
# never let the model under-estimate a question the rules consider complex
level = result.complexity if order[result.complexity] >= order[rule_level] else rule_level
```

```python
# research_agent.decompose
# TEACHING POINT: rules sanity-check the model. A relationship question must not go to vector-only.
if rule_strategy in ("graph", "hybrid") and strategy == "vector":
    strategy = rule_strategy
```

```python
# research_supervisor.analyze
# dictionary matching is authoritative for known entities; the LLM adds intent/recall
analysis["entities"] = rule_based["entities"] or analysis["entities"]
```

With `LLM_PROVIDER=fake` the rules provide the whole answer; with a real provider they act as a floor.

## 5. Two agents worth reading closely

**`GraphAgent.choose_traversal`** – routing by intent, not by generated code:

```python
if "decision" in t or "prevent" in t or "recurrence" in t or "adr" in t:
    return "decisions_for_service"
if "own" in t or "responsible" in t or "team" in t:
    return "owning_team"
if "impact" in t or "affected" in t or "which customers" in t:
    return "impacted_customers"
if "incident" in t:
    return "incidents_for_service"
return "neighbours_of"
```

**`EvidenceVerificationAgent`** – the deterministic floor for fact-checking:

```python
def deterministic_verify(answer_text, citations, evidence):
    # a claim is supported if the evidence it cites shares enough vocabulary with it
    overlap = len(claim_tokens & ev_tokens)
    if overlap >= max(2, int(0.2 * len(claim_tokens))):
        supported = True
```

A claim with **no** citation is unsupported by definition (`note: "no citation"`). That is what makes the
`supported_ratio` meaningful rather than decorative.

## Files to open

- `agents/specialists/base.py` – `call_structured`, `call_text`, `with_retry`
- `agents/specialists/research_supervisor.py` and `research_agent.py`
- `agents/specialists/graph_agent.py`, `sql_agent.py`, `vector_agents.py`
- `agents/specialists/verification_agent.py`, `synthesis_agent.py`
- `agents/rules.py`, `agents/prompts.py`
- `backend/app/schemas/research.py`
- `tests/agents/test_specialists.py`

## Command to run

```bash
.venv/Scripts/python.exe -m pytest tests/agents -q
```

## What students should observe

The five specialist tests pass offline. Then run `make demo` and map each printed section to the agent
that produced it:

```text
=== ANALYSIS ===   research_supervisor.analyze
complexity=complex  entities=['Payments API']  time_range=last quarter

=== QUERY DECOMPOSITION ===   research_agent.decompose
  sq1 [ graph] Which customers were impacted by the Payments API last quarter?  (done)
  sq2 [   sql] What incidents occurred for Payments API last quarter?  (done)
  sq3 [ graph] Which teams own those services for Payments API last quarter?  (done)
  sq4 [hybrid] What decisions were taken to prevent recurrence for Payments API last quarter?  (done)

=== VERIFICATION ===   evidence_verification_agent
  supported ratio: 1.0  (6/6 claims)
```

Four sub-questions, three different strategies, one agent per strategy.

## Modification students can try

Add a `TimelineAgent` that turns incidents plus decisions into a chronological narrative. Give it a
`Timeline` Pydantic schema, call it from a new node after `verify_evidence`, and add it to
`ALL_AGENTS` in `agents/specialists/__init__.py` so it appears on the Agents page. Then write a test asserting the events come back in
date order.

## Common errors

- Giving a schema a field the model cannot know (an id, a timestamp) – it will hallucinate one. Ask for
  what is in the text; compute the rest in Python.
- Removing the rule layer and testing with `LLM_PROVIDER=fake`: the fake model fills fields from field
  names, so the routing collapses.
- Letting a specialist import from `backend/app/api` – specialists must not know about HTTP.

## Production extension

Run independent sub-questions concurrently with `asyncio.gather` (they already have no shared state), add
a real cross-encoder reranker inside `vector_retrieval_agent`, and let `evidence_verification_agent` use a
stronger model than the rest via a second `get_llm()` profile.
