"""
Check missing evidence node — Phase 10 (P10-6a).

Inspects the sub_questions list and identifies sub-questions where
`answered == False` or `evidence` is empty.

Returns a list of unanswered sub-question ids.  If all sub-questions are
answered, the corrective loop is skipped.

This node does NOT call the LLM.
"""
from __future__ import annotations

import logging
from typing import Any

from backend.app.schemas.common import ResearchState

logger = logging.getLogger(__name__)


def check_missing_evidence(state: ResearchState) -> dict[str, Any]:
    """
    LangGraph node: identify unanswered sub-questions.

    Sets state["_unanswered_ids"] (not in ResearchState schema — ephemeral
    routing signal consumed by the corrective_retrieval node and then discarded).

    Also updates `answered` flags on each sub-question based on evidence.
    """
    sub_questions: list[dict[str, Any]] = state.get("sub_questions") or []
    unanswered_ids: list[str] = []

    updated: list[dict[str, Any]] = []
    for sq in sub_questions:
        evidence = sq.get("evidence") or []
        answered = bool(evidence)
        if not answered:
            unanswered_ids.append(sq["id"])
        updated.append({**sq, "answered": answered})

    logger.debug(
        "check_missing_evidence: %d unanswered of %d total",
        len(unanswered_ids),
        len(sub_questions),
    )

    return {
        "sub_questions": updated,
        "_unanswered_ids": unanswered_ids,
    }
