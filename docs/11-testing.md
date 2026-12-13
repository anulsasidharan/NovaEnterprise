# 11 – Testing and Evaluation

## What are we building?

73 pytest tests in seven folders, plus an evaluation harness that scores retrieval, SQL, graph, multi-hop,
citations and grounding on a fixed dataset. All of it runs offline.

## Why?

An AI system has two kinds of correctness. **Deterministic**: does the router route, does the validator
reject, does the API return 403. **Behavioural**: is the retrieved evidence relevant, is the answer
grounded. Unit tests cover the first; an evaluation harness with thresholds covers the second.

## Which concept does it teach?

How to make a non-deterministic system testable: pin the provider (`fake`), pin the data
(`sample_data/`), assert on *structure and evidence* rather than on wording, and put behavioural quality
behind thresholds that catch regressions without failing on noise.

---

## 1. The suite

| Folder | Tests | What it proves |
|---|---|---|
| `tests/unit/` | 37 | SQL validator (9 rejections, LIMIT capping, template selection), Cypher validator, parsing / chunking / entity + relationship extraction / time ranges, guardrails, rules |
| `tests/api/` | 12 | every router, RBAC and 401/403, upload validation and async ingest, approval-gated delete, Cypher rejection, the full research lifecycle |
| `tests/rag/` | 5 | hybrid finds the right postmortem, keyword finds `INC-2031`, semantic + cache, multi-query fusion, graph traversals |
| `tests/agents/` | 5 | each specialist in isolation |
| `tests/workflow/` | 5 | graph shape, canonical question end-to-end, corrective round, simple path, prompt-injection containment |
| `tests/evaluation/` | 4 | the six metrics against their thresholds |
| `tests/deployment/` | 5 | compose parses and has all five services, Dockerfile hygiene, `.env.example` completeness, no committed `.env`, SQL files present |

## 2. Why it runs offline

`tests/conftest.py` sets the environment **before** `app` is imported – that ordering is the whole trick,
because `Settings` is `lru_cache`d at import time:

```python
os.environ.update(
    {
        "DEMO_MODE": "true",
        "LLM_PROVIDER": "fake",
        "EMBEDDING_PROVIDER": "fake",
        "VECTOR_STORE": "memory",
        "GRAPH_STORE": "memory",
        "USE_FAKE_REDIS": "true",
        "REDIS_URL": "",
        "DATABASE_URL": f"sqlite+aiosqlite:///{(_TMP / 'test.db').as_posix()}",
        "CHECKPOINT_DB_PATH": ":memory:",
        "SAMPLE_DATA_DIR": str(_PROJECT_ROOT / "sample_data"),
        "RATE_LIMIT_PER_MINUTE": "100000",
        "JWT_SECRET": "test-secret-...",
    }
)
import httpx  # noqa: E402
from app.main import app  # noqa: E402
```

No network, no API key, no Docker, no Neo4j, no Qdrant. That is what makes the suite usable in CI and on a
student laptop.

## 3. What a good assertion looks like here

Never assert on generated prose. Assert on structure and evidence:

```python
# tests/workflow/test_graph.py
async def test_canonical_question_end_to_end():
    result = await run_question(CANONICAL_QUESTION, DEMO_USERS["analyst"].id)
    assert result["status"] == "completed", result["errors"]
    assert result["complexity"] == "complex"
    # ... strategies used, citations present, citation_check valid == total, supported_ratio > 0
```

```python
async def test_corrective_retrieval_triggers_for_unanswerable_part():
    question = (
        "Which customers were impacted by the Payments API last quarter, "
        "and what is the office parking policy for the Zurich campus?"
    )
    result = await run_question(question, DEMO_USERS["analyst"].id)
    assert result["corrective_rounds"] == 1
    assert "corrective_retrieval" in result["completed_nodes"]
```

And the test that keeps the frontend honest:

```python
def test_graph_shape_matches_frontend_assumptions():
    assert [n for n, _ in GRAPH_NODES] == EXPECTED_NODE_IDS == NODE_ORDER
```

## 4. The evaluation harness

`tests/evaluation/evaluate.py` scores six metrics over `tests/evaluation/datasets/eval_cases.json`:

| Metric | What it measures | CI threshold |
|---|---|---|
| `retrieval_relevance` | does hybrid search return the expected document for a query | ≥ 0.80 |
| `sql_correctness` | do the templates produce the expected rows | = 1.00 |
| `graph_correctness` | do traversals return the expected customers / teams / decisions | = 1.00 |
| `multi_hop` | does a multi-part question cover every part | ≥ 0.66 |
| `citation_support` | does every citation resolve to real evidence | = 1.00 |
| `answer_grounding` | is each claim supported by cited evidence | ≥ 0.50 |

Thresholds sit deliberately **below** current scores so the suite fails on regression, not on noise.

## Files to open

- `tests/conftest.py`
- `tests/workflow/test_graph.py`, `tests/unit/test_sql_validator.py`
- `tests/evaluation/evaluate.py`, `tests/evaluation/datasets/eval_cases.json`
- `tests/deployment/test_deployment_config.py`

## Command to run

```bash
make test                                                  # everything
.venv/Scripts/python.exe -m pytest tests/workflow -q       # one folder
.venv/Scripts/python.exe -m tests.evaluation.evaluate      # the metrics table
```

## What students should observe

```text
73 passed in 4.38s
```

Per folder:

```text
unit: 37 passed in 0.47s      api: 12 passed in 1.39s     rag: 5 passed in 0.44s
agents: 5 passed in 0.42s     workflow: 5 passed in 1.82s evaluation: 4 passed in 1.49s
deployment: 5 passed in 0.37s
```

And the harness:

```text
metric                   score
retrieval_relevance       1.00
sql_correctness           1.00
graph_correctness         1.00
multi_hop                 1.00
citation_support          1.00
answer_grounding          1.00
```

Four and a half seconds for the whole suite, including five end-to-end LangGraph runs. That speed is only
possible because of the offline providers.

## Modification students can try

Add a retrieval case to `tests/evaluation/datasets/eval_cases.json` for a question the corpus **cannot**
answer, and assert the system reports missing evidence rather than inventing. Then break it deliberately:
set `min_ratio=0.0` in `rag/retriever.py::relevance_filter` and watch which tests fail and which do not –
that tells you exactly how much of your safety net is behavioural rather than structural.

## Common errors

- Setting environment variables *after* importing `app` – `get_settings()` is already cached; the test then
  silently runs against your real `.env`.
- Asserting on the exact answer text. The fake provider's wording is an implementation detail.
- Tests that pass individually but fail together because they share the seeded database; use the fixtures.
- **Test-order blindness.** `test_dashboard_and_settings` runs *before* `test_research_lifecycle`, so the
  dashboard is only ever asserted against an empty `workflow_events` table – which is why it does not catch
  the 500 that endpoint returns once events exist (see `docs/MENTOR_GUIDE.md` → Known issues). A test that
  depends on running before another test is not really testing the endpoint.
- Forgetting `asyncio_mode = "auto"` (set in `pyproject.toml`) and wondering why async tests are skipped.

## Production extension

Add an LLM-as-judge evaluation with a stronger model for answer quality, run the harness nightly against a
real provider and track the metrics over time in LangSmith, and add a regression corpus built from real
analyst questions.
