"""Evaluation thresholds (offline, fake provider). Real providers should score at least as high."""

from __future__ import annotations

from tests.evaluation.evaluate import eval_graph, eval_retrieval, eval_sql, eval_workflow, load_cases


async def test_retrieval_relevance():
    assert await eval_retrieval(load_cases()["retrieval"]) >= 0.8


async def test_sql_correctness():
    assert await eval_sql(load_cases()["sql"]) == 1.0


async def test_graph_correctness():
    assert await eval_graph(load_cases()["graph"]) == 1.0


async def test_multi_hop_citations_and_grounding():
    scores = await eval_workflow(load_cases()["workflow"])
    assert scores["multi_hop"] >= 0.66, scores
    assert scores["citation_support"] == 1.0, scores
    assert scores["answer_grounding"] >= 0.5, scores
