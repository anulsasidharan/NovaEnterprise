"""
Assess complexity node — Phase 10 (P10-2).

Classifies the question as simple / moderate / complex based on the
analysis outputs from the previous node.

Deterministic rules:
  - needs_relationships AND needs_aggregation AND len(entities) > 1 → complex
  - needs_relationships OR (len(entities) > 1) → moderate
  - Otherwise → simple

LLM confirmation is optional and always overridden by the rules when
the rules produce a higher complexity level.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from backend.app.core.llm import get_llm
from backend.app.schemas.common import ResearchState

logger = logging.getLogger(__name__)

_COMPLEXITY_LEVELS = ("simple", "moderate", "complex")

_PROMPT = """Given the analysis below, classify this research question as one of:
  simple   — one concept, one source, no relationships
  moderate — multiple concepts or some relationships
  complex  — multiple relationships, aggregations, or cross-system lookup required

Analysis:
  intent: {intent}
  entities: {entities}
  time_range: {time_range}
  needs_relationships: {needs_relationships}
  needs_aggregation: {needs_aggregation}

Return a JSON object: {{"complexity": "simple"|"moderate"|"complex"}}
JSON:"""


def _deterministic_complexity(state: ResearchState) -> str:
    entities = state.get("entities") or []
    needs_rel = state.get("needs_relationships", False)
    needs_agg = state.get("needs_aggregation", False)

    if needs_rel and needs_agg and len(entities) > 1:
        return "complex"
    if needs_rel or len(entities) > 1:
        return "moderate"
    return "simple"


def assess_complexity(state: ResearchState) -> dict[str, Any]:
    """
    LangGraph node: set state["complexity"].

    Uses deterministic rules first; LLM result is accepted only if it
    produces a *higher* complexity level (never downgrade deterministic output).
    """
    errors = list(state.get("errors") or [])
    rule_complexity = _deterministic_complexity(state)

    try:
        llm = get_llm()
        prompt = _PROMPT.format(
            intent=state.get("intent", "research"),
            entities=state.get("entities", []),
            time_range=state.get("time_range"),
            needs_relationships=state.get("needs_relationships", False),
            needs_aggregation=state.get("needs_aggregation", False),
        )
        result = llm.invoke(prompt)
        raw = result.content if hasattr(result, "content") else str(result)
        raw = raw.strip()
        if raw.startswith("```"):
            raw = "\n".join(
                l for l in raw.splitlines() if not l.strip().startswith("```")
            ).strip()
        parsed = json.loads(raw)
        llm_level = parsed.get("complexity", "simple")
        if llm_level not in _COMPLEXITY_LEVELS:
            llm_level = "simple"
    except Exception as exc:
        logger.warning("assess_complexity LLM failed: %s", exc)
        errors.append(f"assess_complexity: {exc}")
        llm_level = "simple"

    # Take the higher of deterministic and LLM result
    rule_idx = _COMPLEXITY_LEVELS.index(rule_complexity)
    llm_idx = _COMPLEXITY_LEVELS.index(llm_level)
    complexity = _COMPLEXITY_LEVELS[max(rule_idx, llm_idx)]

    logger.debug(
        "assess_complexity: rule=%s llm=%s final=%s",
        rule_complexity, llm_level, complexity,
    )

    result_dict: dict[str, Any] = {"complexity": complexity}
    if errors:
        result_dict["errors"] = errors
    return result_dict
