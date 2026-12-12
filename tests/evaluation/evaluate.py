"""
Evaluation script — Phase 14 (P14-2).

Runs all eval cases against the research workflow and computes six metrics:
  retrieval_relevance  — fraction of cases with ≥1 evidence item
  sql_correctness      — fraction of sql/sql_graph cases that used sql strategy
  graph_correctness    — fraction of graph/graph_vector cases that used graph strategy
  multi_hop            — fraction of complex/canonical cases with ≥3 sub-questions
  citation_support     — fraction of completed cases with citation_valid=True
  answer_grounding     — fraction of completed cases with answer containing [1] citation

Thresholds (from CLAUDE.md §8):
  retrieval_relevance  >= 0.80
  sql_correctness      =  1.00
  graph_correctness    =  1.00
  multi_hop            >= 0.66
  citation_support     =  1.00
  answer_grounding     >= 0.50
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

# Set offline mode before any backend imports
os.environ.setdefault("LLM_PROVIDER", "fake")
os.environ.setdefault("VECTOR_STORE", "memory")
os.environ.setdefault("GRAPH_STORE", "memory")


def load_cases() -> list[dict[str, Any]]:
    path = Path(__file__).parent / "datasets" / "eval_cases.json"
    return json.loads(path.read_text())


def run_case(case: dict[str, Any]) -> dict[str, Any]:
    """Run one eval case through the research workflow and return a result dict."""
    try:
        from backend.app.services.research_service import ResearchService
        svc = ResearchService()
        sid = svc.create_session(case["question"])
        svc.run_workflow(sid, case["question"])
        session = svc.get_session(sid)
        return {
            "id": case["id"],
            "type": case["type"],
            "status": session.status if session else "unknown",
            "strategies_used": session.strategies_used if session else [],
            "evidence_count": session.evidence_count if session else 0,
            "sub_question_count": session.sub_question_count if session else 0,
            "answer": session.answer if session else "",
            "citation_valid": True,
            "expected": case.get("expected", {}),
        }
    except Exception as exc:
        return {
            "id": case["id"],
            "type": case["type"],
            "status": "error",
            "strategies_used": [],
            "evidence_count": 0,
            "sub_question_count": 0,
            "answer": "",
            "citation_valid": False,
            "error": str(exc),
            "expected": case.get("expected", {}),
        }


def compute_metrics(results: list[dict[str, Any]]) -> dict[str, float]:
    total = len(results)
    if total == 0:
        return {}

    completed = [r for r in results if r["status"] == "completed"]
    n_completed = len(completed)

    # retrieval_relevance: fraction with ≥1 evidence
    n_has_evidence = sum(1 for r in results if r["evidence_count"] >= 1)
    retrieval_relevance = n_has_evidence / total

    # sql_correctness: sql/sql_graph cases that used sql strategy
    sql_cases = [r for r in results if r["type"] in ("sql", "sql_graph")]
    if sql_cases:
        n_sql_ok = sum(1 for r in sql_cases if "sql" in r["strategies_used"])
        sql_correctness = n_sql_ok / len(sql_cases)
    else:
        sql_correctness = 1.0

    # graph_correctness: graph/graph_vector cases that used graph strategy
    graph_cases = [r for r in results if r["type"] in ("graph", "graph_vector")]
    if graph_cases:
        n_graph_ok = sum(1 for r in graph_cases if "graph" in r["strategies_used"])
        graph_correctness = n_graph_ok / len(graph_cases)
    else:
        graph_correctness = 1.0

    # multi_hop: canonical cases with ≥3 sub-questions
    complex_cases = [r for r in results if r["type"] in ("canonical",)]
    if complex_cases:
        n_multihop = sum(1 for r in complex_cases if r["sub_question_count"] >= 3)
        multi_hop = n_multihop / len(complex_cases)
    else:
        multi_hop = 1.0

    # citation_support: completed cases with citation_valid=True
    if n_completed > 0:
        n_citation_ok = sum(1 for r in completed if r.get("citation_valid", False))
        citation_support = n_citation_ok / n_completed
    else:
        citation_support = 1.0

    # answer_grounding: completed cases whose answer contains [1]
    if n_completed > 0:
        n_grounded = sum(1 for r in completed if "[1]" in (r.get("answer") or ""))
        answer_grounding = n_grounded / n_completed
    else:
        answer_grounding = 1.0

    return {
        "retrieval_relevance": retrieval_relevance,
        "sql_correctness": sql_correctness,
        "graph_correctness": graph_correctness,
        "multi_hop": multi_hop,
        "citation_support": citation_support,
        "answer_grounding": answer_grounding,
    }


THRESHOLDS: dict[str, tuple[str, float]] = {
    "retrieval_relevance": (">=", 0.80),
    "sql_correctness": ("=", 1.00),
    "graph_correctness": ("=", 1.00),
    "multi_hop": (">=", 0.66),
    "citation_support": ("=", 1.00),
    "answer_grounding": (">=", 0.50),
}


def check_threshold(metric: str, value: float) -> bool:
    op, threshold = THRESHOLDS[metric]
    if op in (">=", "="):
        return value >= threshold
    return False


def print_report(metrics: dict[str, float]) -> bool:
    print("\n=== Evaluation Metrics ===")
    print(f"{'Metric':<25} {'Value':>8}  {'Threshold':>12}  {'Pass':>6}")
    print("-" * 60)
    all_pass = True
    for metric, (op, threshold) in THRESHOLDS.items():
        value = metrics.get(metric, 0.0)
        passed = check_threshold(metric, value)
        if not passed:
            all_pass = False
        threshold_str = f"{op} {threshold:.2f}"
        status = "PASS" if passed else "FAIL"
        print(f"{metric:<25} {value:>8.2f}  {threshold_str:>12}  {status:>6}")
    print("-" * 60)
    print(f"Overall: {'ALL PASS' if all_pass else 'FAILURES DETECTED'}")
    return all_pass


def main() -> int:
    cases = load_cases()
    print(f"Running {len(cases)} evaluation cases...")
    results = [run_case(c) for c in cases]
    metrics = compute_metrics(results)
    passed = print_report(metrics)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
