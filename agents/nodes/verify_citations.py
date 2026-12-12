"""
Verify citations node — Phase 10 (P10-9).

Checks that every [n] citation marker in the answer refers to an evidence
item that actually exists.

CLAUDE.md invariant 5: this is the second separate verification node.
  - verify_evidence  → evidence coverage (previous node)
  - verify_citations → answer citation validity (this node)

This node does NOT call the LLM.  Verification is deterministic:
  1. Extract all [n] patterns from the answer
  2. For each n, check that ev-NNN (where NNN = zero-padded n) exists
     in state["evidence"]
  3. Report invalid citations and set citation_valid accordingly
"""
from __future__ import annotations

import logging
import re
from typing import Any

from backend.app.schemas.common import ResearchState

logger = logging.getLogger(__name__)

_CITATION_PATTERN = re.compile(r"\[(\d+)\]")


def verify_citations(state: ResearchState) -> dict[str, Any]:
    """
    LangGraph node: validate that every [n] in the answer resolves to evidence.

    Returns:
      citation_valid    bool      — True when all citations are valid
      invalid_citations list[str] — citation strings that have no matching evidence
    """
    answer = state.get("answer") or ""
    evidence: list[dict[str, Any]] = state.get("evidence") or []

    # Build a set of valid evidence numbers from ids like "ev-001", "ev-002", …
    valid_numbers: set[int] = set()
    for ev in evidence:
        ev_id = ev.get("id", "")
        if ev_id.startswith("ev-"):
            try:
                valid_numbers.add(int(ev_id[3:]))
            except ValueError:
                pass

    # Also accept 1-indexed positional match (citation [1] = first evidence item)
    for i in range(1, len(evidence) + 1):
        valid_numbers.add(i)

    cited_numbers = [int(m) for m in _CITATION_PATTERN.findall(answer)]
    invalid: list[str] = [
        f"[{n}]" for n in cited_numbers if n not in valid_numbers
    ]

    citation_valid = len(invalid) == 0
    if not citation_valid:
        logger.warning("verify_citations: invalid citations: %s", invalid)
    else:
        logger.debug(
            "verify_citations: all %d citations valid", len(cited_numbers)
        )

    return {
        "citation_valid": citation_valid,
        "invalid_citations": invalid,
    }
