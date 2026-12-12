"""
Retrieval orchestration and collect evidence node — Phase 10 (P10-5).

This node dispatches each sub-question to the correct retriever, then
merges, deduplicates, and assigns stable ids to all Evidence items.

Dispatch logic:
  strategy == "vector"  → HybridRetriever (semantic only)
  strategy == "sql"     → SQLAgent
  strategy == "graph"   → GraphAgent
  strategy == "hybrid"  → HybridRetriever (full hybrid)

After dispatch, all results are merged into one evidence list:
  - Duplicate content is removed (by content hash)
  - Each Evidence item gets a stable id: "ev-NNN"
  - The sub_question.evidence list is updated with its own items
  - strategies_used is set from the actual strategies run
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any

from backend.app.schemas.common import ResearchState, StrategyEnum
from agents.nodes.sql_agent import run_sql_agent
from agents.nodes.graph_agent import run_graph_agent

logger = logging.getLogger(__name__)


def _content_hash(content: str) -> str:
    return hashlib.md5(content.encode()).hexdigest()


def _run_vector(sub_question: str) -> list[dict[str, Any]]:
    try:
        from rag.retriever import retrieve
        evidence = retrieve(sub_question, StrategyEnum.vector)
        return [e.model_dump() for e in evidence]
    except Exception:
        logger.exception("vector retrieval failed for: %s", sub_question[:60])
        return []


def _run_hybrid(sub_question: str) -> list[dict[str, Any]]:
    try:
        from rag.retriever import retrieve
        evidence = retrieve(sub_question, StrategyEnum.hybrid)
        return [e.model_dump() for e in evidence]
    except Exception:
        logger.exception("hybrid retrieval failed for: %s", sub_question[:60])
        return []


def collect_evidence(state: ResearchState) -> dict[str, Any]:
    """
    LangGraph node: run all retrievers and merge evidence.

    Returns updated state keys:
      sub_questions   — each has an `evidence` list of its own items
      evidence        — merged, deduplicated, id-stamped list of all items
      strategies_used — list of strategies that actually ran
    """
    errors = list(state.get("errors") or [])
    sub_questions: list[dict[str, Any]] = state.get("sub_questions") or []

    all_items: list[dict[str, Any]] = []
    strategies_run: set[str] = set()
    seen_hashes: set[str] = set()

    updated_sqs: list[dict[str, Any]] = []

    for sq in sub_questions:
        strategy = sq.get("strategy", "hybrid")
        text = sq.get("text", "")
        sq_items: list[dict[str, Any]] = []

        try:
            if strategy == "sql":
                sq_items = run_sql_agent(text)
                strategies_run.add("sql")
            elif strategy == "graph":
                items, _ = run_graph_agent(text)
                sq_items = items
                strategies_run.add("graph")
            elif strategy == "vector":
                sq_items = _run_vector(text)
                strategies_run.add("vector")
            else:  # hybrid
                sq_items = _run_hybrid(text)
                strategies_run.add("vector")
                # hybrid may also pull graph
                graph_items, _ = run_graph_agent(text)
                sq_items.extend(graph_items)
                if graph_items:
                    strategies_run.add("graph")
        except Exception as exc:
            logger.exception("collect_evidence dispatch failed for sq=%s", sq.get("id"))
            errors.append(f"collect_evidence[{sq.get('id')}]: {exc}")

        # Deduplicate by content hash
        unique_sq_items: list[dict[str, Any]] = []
        for item in sq_items:
            h = _content_hash(item.get("content", ""))
            if h not in seen_hashes:
                seen_hashes.add(h)
                unique_sq_items.append(item)

        all_items.extend(unique_sq_items)
        updated_sqs.append({**sq, "evidence": unique_sq_items, "answered": bool(unique_sq_items)})

    # Assign stable citation ids
    for i, item in enumerate(all_items):
        item["id"] = f"ev-{i + 1:03d}"

    logger.debug(
        "collect_evidence: %d total items from strategies %s",
        len(all_items),
        sorted(strategies_run),
    )

    result: dict[str, Any] = {
        "sub_questions": updated_sqs,
        "evidence": all_items,
        "strategies_used": sorted(strategies_run),
    }
    if errors:
        result["errors"] = errors
    return result
