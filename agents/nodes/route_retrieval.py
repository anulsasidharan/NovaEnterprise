"""
Route retrieval node — Phase 10 (P10-4).

Re-applies routing rules to the sub_questions list as a final check
before the retrieval phase begins.  This is a lightweight guard node
that catches any strategy values that slipped through decompose without
passing the deterministic rules.

It does NOT call the LLM; it only applies apply_routing_rules().
"""
from __future__ import annotations

import logging
from typing import Any

from backend.app.schemas.common import ResearchState
from agents.rules import apply_routing_rules

logger = logging.getLogger(__name__)


def route_retrieval(state: ResearchState) -> dict[str, Any]:
    """
    LangGraph node: re-validate and finalise retrieval strategies.

    This node is intentionally lightweight.  Expensive rule re-derivation
    was already done in decompose; this is just the safety gate.
    """
    sub_questions: list[dict[str, Any]] = state.get("sub_questions") or []

    if not sub_questions:
        logger.warning("route_retrieval: no sub_questions in state")
        return {}

    routed = apply_routing_rules(sub_questions, state)

    strategies_used = list({sq["strategy"] for sq in routed})

    logger.debug(
        "route_retrieval: %d sub-questions, strategies=%s",
        len(routed),
        strategies_used,
    )

    return {
        "sub_questions": routed,
        "strategies_used": strategies_used,
    }
