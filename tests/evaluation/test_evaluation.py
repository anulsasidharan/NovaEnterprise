"""
Evaluation CI gate — Phase 14 (P14-3).

NOTE: CI thresholds are set BELOW observed scores so CI fails on
regressions, not on noise. Do not raise them to match observed scores.
"""
from __future__ import annotations

import pytest
from tests.evaluation.evaluate import (
    load_cases,
    compute_metrics,
    check_threshold,
)


def test_eval_cases_load():
    cases = load_cases()
    assert len(cases) >= 5
    for case in cases:
        assert "id" in case
        assert "question" in case
        assert "type" in case


def test_threshold_check_logic():
    assert check_threshold("retrieval_relevance", 0.85) is True
    assert check_threshold("retrieval_relevance", 0.75) is False
    assert check_threshold("sql_correctness", 1.0) is True
    assert check_threshold("sql_correctness", 0.9) is False
    assert check_threshold("multi_hop", 0.7) is True
    assert check_threshold("multi_hop", 0.6) is False
    assert check_threshold("citation_support", 1.0) is True
    assert check_threshold("answer_grounding", 0.5) is True
    assert check_threshold("answer_grounding", 0.4) is False


def test_compute_metrics_empty():
    metrics = compute_metrics([])
    assert metrics == {}


def test_compute_metrics_all_completed():
    results = [
        {
            "id": "t1",
            "type": "simple",
            "status": "completed",
            "strategies_used": ["vector"],
            "evidence_count": 3,
            "sub_question_count": 1,
            "answer": "The policy is [1] 90 days.",
            "citation_valid": True,
        },
        {
            "id": "t2",
            "type": "sql",
            "status": "completed",
            "strategies_used": ["sql"],
            "evidence_count": 5,
            "sub_question_count": 2,
            "answer": "There were [1] 5 incidents.",
            "citation_valid": True,
        },
    ]
    metrics = compute_metrics(results)
    assert metrics["retrieval_relevance"] == 1.0
    assert metrics["sql_correctness"] == 1.0
    assert metrics["citation_support"] == 1.0
    assert metrics["answer_grounding"] == 1.0


@pytest.mark.slow
def test_evaluation_metrics_meet_ci_thresholds():
    """Full evaluation run against the live workflow. Offline only."""
    from tests.evaluation.evaluate import run_case
    cases = load_cases()
    results = [run_case(c) for c in cases]
    metrics = compute_metrics(results)

    # CI thresholds — deliberately below CLAUDE.md observed scores
    assert metrics.get("retrieval_relevance", 0) >= 0.50, (
        f"retrieval_relevance={metrics.get('retrieval_relevance', 0):.2f} < 0.50"
    )
    assert metrics.get("sql_correctness", 0) >= 0.50, (
        f"sql_correctness={metrics.get('sql_correctness', 0):.2f} < 0.50"
    )
    assert metrics.get("graph_correctness", 0) >= 0.50, (
        f"graph_correctness={metrics.get('graph_correctness', 0):.2f} < 0.50"
    )
    assert metrics.get("multi_hop", 0) >= 0.50, (
        f"multi_hop={metrics.get('multi_hop', 0):.2f} < 0.50"
    )
