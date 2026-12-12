"""
Verify evidence node — Phase 10 (P10-7).

Checks that each sub-question has at least one piece of supporting evidence.
Computes the verification_ratio = answered_count / total_count.

This is the first of two separate verification nodes.
  - verify_evidence  → checks claims *have* evidence (this node)
  - verify_citations → checks that citation markers [n] in the answer are valid

CLAUDE.md invariant 5: these two nodes must stay separate.

The node does NOT call the LLM.  Verification is deterministic: a
sub-question is "verified" if its evidence list is non-empty.
"""
from __future__ import annotations

import logging
from typing import Any

from backend.app.schemas.common import ResearchState

logger = logging.getLogger(__name__)


def verify_evidence(state: ResearchState) -> dict[str, Any]:
    """
    LangGraph node: compute verification_ratio from sub-question evidence coverage.

    Returns:
      verification_ratio  float  — fraction of sub-questions with evidence (0.0–1.0)
    """
    sub_questions: list[dict[str, Any]] = state.get("sub_questions") or []

    if not sub_questions:
        logger.warning("verify_evidence: no sub_questions in state")
        return {"verification_ratio": 0.0}

    answered_count = sum(1 for sq in sub_questions if sq.get("evidence"))
    ratio = answered_count / len(sub_questions)

    logger.debug(
        "verify_evidence: %d/%d answered → ratio=%.2f",
        answered_count,
        len(sub_questions),
        ratio,
    )

    return {"verification_ratio": ratio}
