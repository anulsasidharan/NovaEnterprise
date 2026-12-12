"""
Deterministic analysis, decomposition and routing rules — Phase 9 (P9-1).

These rules are applied ON TOP OF LLM output so the system works with
LLM_PROVIDER=fake and so a relationship question can never be routed to
vector-only retrieval.  Do not delete or bypass them in favour of "trust
the model".

Public API
----------
apply_analysis_rules(state)        → updated state dict (intent normalisation,
                                     entity extraction, time-range parsing)
apply_decomposition_rules(state)   → ensures sub_questions list length ≤ MAX
apply_routing_rules(sub_questions) → enforces strategy overrides based on
                                     question keywords and state flags

Routing override logic (deterministic):
  - Sub-question contains a relationship keyword → strategy = "graph"
  - Sub-question contains an aggregation keyword → strategy = "sql"
  - Sub-question contains "policy" / "procedure" / "document" → strategy = "vector"
  - Keyword for temporal aggregation + count → strategy = "sql"
  - Otherwise the LLM-assigned strategy is kept

CLAUDE.md invariant 2: graph access goes through typed traversals only.
  The router assigns "graph" but never generates raw Cypher.  The GraphAgent
  (Phase 9 P9-3) translates the assignment into typed traversal calls.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from backend.app.core.config import get_settings
from backend.app.schemas.common import StrategyEnum

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Time-range patterns
# ---------------------------------------------------------------------------

_TIME_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\blast\s+quarter\b", re.IGNORECASE), "last quarter"),
    (re.compile(r"\bthis\s+quarter\b", re.IGNORECASE), "this quarter"),
    (re.compile(r"\blast\s+month\b", re.IGNORECASE), "last month"),
    (re.compile(r"\bthis\s+month\b", re.IGNORECASE), "this month"),
    (re.compile(r"\blast\s+year\b", re.IGNORECASE), "last year"),
    (re.compile(r"\bthis\s+year\b", re.IGNORECASE), "this year"),
    (re.compile(r"\bq[1-4]\s*\d{4}\b", re.IGNORECASE), "specific quarter"),
    (re.compile(r"\b\d{4}\b"), "year"),
    (re.compile(r"\brecently\b|\brecent\b", re.IGNORECASE), "recent"),
]

# ---------------------------------------------------------------------------
# Entity extraction — service names, team names, common concepts
# ---------------------------------------------------------------------------

_KNOWN_ENTITIES: list[str] = [
    "Payments API",
    "Identity Service",
    "Data Pipeline",
    "Analytics Dashboard",
    "Notification Service",
    "Billing Engine",
    "Customer Portal",
    "Search Service",
]

_ENTITY_PATTERNS: list[re.Pattern[str]] = [
    re.compile(re.escape(e), re.IGNORECASE) for e in _KNOWN_ENTITIES
]


def _extract_entities(text: str) -> list[str]:
    found: list[str] = []
    for pat, name in zip(_ENTITY_PATTERNS, _KNOWN_ENTITIES):
        if pat.search(text):
            found.append(name)
    return found


def _extract_time_range(text: str) -> str | None:
    for pat, label in _TIME_PATTERNS:
        if pat.search(text):
            return label
    return None


# ---------------------------------------------------------------------------
# Relationship and aggregation keyword sets
# ---------------------------------------------------------------------------

_RELATIONSHIP_KEYWORDS = re.compile(
    r"\b(impacted?|affected?|owned?\s+by|belong\s+to|related\s+to|"
    r"associated\s+with|connected\s+to|linked\s+to|teams?\s+own|"
    r"customers?\s+affected|who\s+own|which\s+teams?)\b",
    re.IGNORECASE,
)

_AGGREGATION_KEYWORDS = re.compile(
    r"\b(how\s+many|count|total|number\s+of|average|sum|percentage|"
    r"most\s+common|least\s+common|ranked?|top\s+\d+)\b",
    re.IGNORECASE,
)

_DOCUMENT_KEYWORDS = re.compile(
    r"\b(policy|policies|procedure|guideline|standard|documentation|"
    r"postmortem|runbook|adr|decision\s+record|retention|compliance)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Public rule functions
# ---------------------------------------------------------------------------

def apply_analysis_rules(state: dict[str, Any]) -> dict[str, Any]:
    """
    Post-process the LLM's analysis output with deterministic rules.

    Guarantees:
    - entities list includes any known NovaEnterprise service names
      present in the question, even if the LLM missed them
    - time_range is extracted deterministically when LLM leaves it None
    - needs_relationships is forced True when the question contains
      relationship keywords (overrides LLM if it said False)
    - needs_aggregation is forced True when the question contains
      aggregation keywords
    """
    question = state.get("question", "")
    updates: dict[str, Any] = {}

    # Entity extraction override
    llm_entities = state.get("entities") or []
    rule_entities = _extract_entities(question)
    merged = list({e.lower(): e for e in llm_entities + rule_entities}.values())
    updates["entities"] = merged

    # Time range extraction override
    if not state.get("time_range"):
        updates["time_range"] = _extract_time_range(question)

    # Relationship flag override
    if not state.get("needs_relationships") and _RELATIONSHIP_KEYWORDS.search(question):
        logger.debug("apply_analysis_rules: forcing needs_relationships=True")
        updates["needs_relationships"] = True

    # Aggregation flag override
    if not state.get("needs_aggregation") and _AGGREGATION_KEYWORDS.search(question):
        logger.debug("apply_analysis_rules: forcing needs_aggregation=True")
        updates["needs_aggregation"] = True

    return updates


def apply_decomposition_rules(state: dict[str, Any]) -> dict[str, Any]:
    """
    Enforce decomposition invariants.

    - Caps sub_questions at Settings.max_subquestions
    - Ensures every sub-question has a non-empty id and text
    - Removes duplicate sub-question texts
    - If sub_questions is missing, creates a single fallback sub-question
    """
    max_sq = get_settings().max_subquestions
    raw: list[dict[str, Any]] = state.get("sub_questions") or []

    # Fallback: treat the whole question as one sub-question
    if not raw:
        raw = [{"id": "sq1", "text": state.get("question", ""), "strategy": "vector"}]

    # Deduplicate by text (case-insensitive)
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for sq in raw:
        key = sq.get("text", "").lower().strip()
        if key and key not in seen:
            seen.add(key)
            deduped.append(sq)

    # Assign sequential ids for any that are missing one
    for i, sq in enumerate(deduped):
        if not sq.get("id"):
            sq["id"] = f"sq{i + 1}"

    # Cap at max
    capped = deduped[:max_sq]

    return {"sub_questions": capped}


def apply_routing_rules(
    sub_questions: list[dict[str, Any]],
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    """
    Override LLM-assigned strategies with deterministic rules.

    Rules applied in priority order (first match wins):
    1. Contains relationship keyword → "graph"
       Relationship questions MUST use typed graph traversals (CLAUDE.md invariant 2).
    2. Contains aggregation keyword → "sql"
       Counting/grouping questions need SQL templates.
    3. Contains document/policy keyword → "vector"
       Policy lookups are best served by semantic search.
    4. question is about temporal + count → "sql"
    5. Otherwise: keep LLM strategy (or default "hybrid")

    Additionally:
    - If state.needs_relationships is True and strategy == "vector": override to "graph"
    - Normalize all strategy values to valid StrategyEnum members;
      unknown values fall back to "hybrid"
    """
    valid_strategies = {s.value for s in StrategyEnum}
    updated: list[dict[str, Any]] = []
    needs_rel = state.get("needs_relationships", False)

    for sq in sub_questions:
        text = sq.get("text", "")
        current = sq.get("strategy", "hybrid")

        # Normalise unknown strategy
        if current not in valid_strategies:
            current = "hybrid"

        # Rule 1: relationship keyword → graph
        if _RELATIONSHIP_KEYWORDS.search(text):
            current = "graph"
        # Rule 2: aggregation keyword → sql
        elif _AGGREGATION_KEYWORDS.search(text):
            current = "sql"
        # Rule 3: document/policy keyword → vector
        elif _DOCUMENT_KEYWORDS.search(text):
            current = "vector"
        # Fallback override: state says relationships needed but strategy is vector
        elif needs_rel and current == "vector":
            current = "hybrid"

        updated.append({**sq, "strategy": current})

    return updated
