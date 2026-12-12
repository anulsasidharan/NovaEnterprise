"""
Corrective retrieval node — Phase 10 (P10-6b).

Re-runs retrieval for unanswered sub-questions, up to MAX_CORRECTIVE_ROUNDS.

The bounded loop invariant (CLAUDE.md §4, rule 3) is enforced here:
  - corrective_rounds is incremented on each pass
  - If corrective_rounds >= MAX_CORRECTIVE_ROUNDS the loop exits without
    running any more retrievals

Strategy escalation on correction:
  - If the original strategy was "vector" → escalate to "hybrid"
  - If the original strategy was "sql"    → try "hybrid" as fallback
  - If the original strategy was "graph"  → try "hybrid" as fallback
  - If already "hybrid"                   → no escalation, just retry

After running, the evidence list is updated and answered flags are set.
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any

from backend.app.core.config import get_settings
from backend.app.schemas.common import ResearchState
from agents.nodes.sql_agent import run_sql_agent
from agents.nodes.graph_agent import run_graph_agent

logger = logging.getLogger(__name__)

_ESCALATION: dict[str, str] = {
    "vector": "hybrid",
    "sql": "hybrid",
    "graph": "hybrid",
    "hybrid": "hybrid",
}


def _content_hash(content: str) -> str:
    return hashlib.md5(content.encode()).hexdigest()


def corrective_retrieval(state: ResearchState) -> dict[str, Any]:
    """
    LangGraph node: re-run retrieval for unanswered sub-questions.

    Respects MAX_CORRECTIVE_ROUNDS (CLAUDE.md invariant 3).
    """
    errors = list(state.get("errors") or [])
    max_rounds = get_settings().max_corrective_rounds
    corrective_rounds = int(state.get("corrective_rounds") or 0)

    if corrective_rounds >= max_rounds:
        logger.debug(
            "corrective_retrieval: at max rounds (%d), skipping", max_rounds
        )
        return {"corrective_rounds": corrective_rounds}

    unanswered_ids: list[str] = state.get("_unanswered_ids") or []
    if not unanswered_ids:
        return {"corrective_rounds": corrective_rounds}

    sub_questions: list[dict[str, Any]] = state.get("sub_questions") or []
    existing_evidence: list[dict[str, Any]] = state.get("evidence") or []
    seen_hashes: set[str] = {
        _content_hash(e.get("content", "")) for e in existing_evidence
    }

    new_items: list[dict[str, Any]] = []
    updated_sqs = list(sub_questions)

    for i, sq in enumerate(updated_sqs):
        if sq["id"] not in unanswered_ids:
            continue

        original_strategy = sq.get("strategy", "hybrid")
        fallback = _ESCALATION.get(original_strategy, "hybrid")
        text = sq.get("text", "")

        logger.debug(
            "corrective_retrieval: sq=%s strategy %s→%s",
            sq["id"], original_strategy, fallback,
        )

        corrected: list[dict[str, Any]] = []
        try:
            if fallback == "hybrid":
                from rag.retriever import retrieve
                from backend.app.schemas.common import StrategyEnum
                hybrid_ev = retrieve(text, StrategyEnum.hybrid)
                corrected.extend([e.model_dump() for e in hybrid_ev])
                # Also try graph for hybrid fallback
                graph_items, _ = run_graph_agent(text)
                corrected.extend(graph_items)
        except Exception as exc:
            logger.exception("corrective_retrieval failed for sq=%s", sq["id"])
            errors.append(f"corrective_retrieval[{sq['id']}]: {exc}")

        # Deduplicate
        unique: list[dict[str, Any]] = []
        for item in corrected:
            h = _content_hash(item.get("content", ""))
            if h not in seen_hashes:
                seen_hashes.add(h)
                unique.append(item)

        new_items.extend(unique)
        all_sq_evidence = list(sq.get("evidence") or []) + unique
        updated_sqs[i] = {**sq, "evidence": all_sq_evidence, "answered": bool(all_sq_evidence)}

    # Merge new items into evidence list with updated ids
    combined = existing_evidence + new_items
    for j, item in enumerate(combined):
        item["id"] = f"ev-{j + 1:03d}"

    result: dict[str, Any] = {
        "sub_questions": updated_sqs,
        "evidence": combined,
        "corrective_rounds": corrective_rounds + 1,
    }
    if errors:
        result["errors"] = errors
    return result
