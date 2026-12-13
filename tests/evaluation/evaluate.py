"""Evaluation harness for the research platform.

Metrics (all computable offline with the fake provider):
  retrieval_relevance    - expected document appears in top-k hybrid results
  sql_correctness        - template SQL returns the expected identifiers
  graph_correctness      - graph traversal returns the expected node names
  multi_hop              - full workflow answer mentions every expected entity across hops
  citation_support       - share of [n] markers that resolve to real evidence
  answer_grounding       - share of claims the verifier marks as supported

Run:  python -m tests.evaluation.evaluate        (prints a table)  or via pytest thresholds.
PRODUCTION EXTENSION: log these to LangSmith datasets / experiments and track them per release.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from app.core.security import DEMO_USERS
from app.services.research_service import run_question
from rag.graph_store import get_graph_store
from rag.retriever import retrieve
from rag.sql_retrieval import run_template

DATASET = Path(__file__).parent / "datasets" / "eval_cases.json"


def load_cases() -> dict[str, list[dict[str, Any]]]:
    return json.loads(DATASET.read_text(encoding="utf-8"))


async def eval_retrieval(cases: list[dict[str, Any]]) -> float:
    hits = 0
    for case in cases:
        evidence, _ = await retrieve(case["query"], top_k=case.get("k", 3), use_cache=False)
        if any(case["expected_slug"] == (e.metadata or {}).get("slug") for e in evidence):
            hits += 1
    return hits / len(cases)


async def eval_sql(cases: list[dict[str, Any]]) -> float:
    ok = 0
    for case in cases:
        result = await run_template(case["template"], **case["params"])
        values = {str(v) for row in result.rows for v in row.values()}
        if result.error is None and set(case["expected_values"]) <= values:
            ok += 1
    return ok / len(cases)


async def eval_graph(cases: list[dict[str, Any]]) -> float:
    store = get_graph_store()
    ok = 0
    for case in cases:
        fn = getattr(store, case["traversal"])
        result = await fn(*case["args"])
        names = {
            str(
                n.properties.get("name")
                or n.properties.get("decision_number")
                or n.properties.get("incident_number")
            )
            for p in result.paths
            for n in p.nodes
        }
        if set(case["expected_nodes"]) <= names:
            ok += 1
    return ok / len(cases)


async def eval_workflow(cases: list[dict[str, Any]]) -> dict[str, float]:
    multi_hop, citation, grounding = [], [], []
    for case in cases:
        result = await run_question(case["question"], DEMO_USERS["analyst"].id)
        text = (result.get("answer") or {}).get("text", "")
        multi_hop.append(all(e in text for e in case["expected_entities"]))
        check = result.get("citation_check") or {"total": 0, "valid": 0}
        citation.append(check["valid"] / check["total"] if check["total"] else 0.0)
        grounding.append(float((result.get("verification") or {}).get("supported_ratio") or 0.0))
    n = len(cases) or 1
    return {
        "multi_hop": sum(multi_hop) / n,
        "citation_support": sum(citation) / n,
        "answer_grounding": sum(grounding) / n,
    }


async def run_all() -> dict[str, float]:
    cases = load_cases()
    scores = {
        "retrieval_relevance": await eval_retrieval(cases["retrieval"]),
        "sql_correctness": await eval_sql(cases["sql"]),
        "graph_correctness": await eval_graph(cases["graph"]),
    }
    scores.update(await eval_workflow(cases["workflow"]))
    return scores


async def _main() -> None:
    from app.services.seed_service import bootstrap_demo_data

    await bootstrap_demo_data()
    scores = await run_all()
    print(f"{'metric':<22}{'score':>8}")
    for k, v in scores.items():
        print(f"{k:<22}{v:>8.2f}")
    from agents.checkpointer import close_checkpointer

    await close_checkpointer()


if __name__ == "__main__":
    asyncio.run(_main())
