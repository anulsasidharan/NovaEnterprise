"""
Analyze query node — Phase 10 (P10-1).

Extracts: intent, entities, time_range, needs_relationships, needs_aggregation.

LLM output is post-processed by apply_analysis_rules() so the node works
correctly with LLM_PROVIDER=fake and without an API key.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from backend.app.core.llm import get_llm
from backend.app.schemas.common import ResearchState
from agents.rules import apply_analysis_rules

logger = logging.getLogger(__name__)

_PROMPT = """Analyze the following research question and extract structured information.
Return a JSON object with these fields:
  intent         (string)   — brief phrase describing the goal
  entities       (list)     — named entities mentioned (services, teams, customers)
  time_range     (string|null) — time period if mentioned, else null
  needs_relationships (bool) — true if question asks about connections between entities
  needs_aggregation   (bool) — true if question asks for counts or totals

Question: {question}

JSON:"""


def analyze_query(state: ResearchState) -> dict[str, Any]:
    """
    LangGraph node: analyze the question and populate intent/entity/flag fields.

    Returns a partial state dict with keys:
      intent, entities, time_range, needs_relationships, needs_aggregation
    """
    question = state.get("question", "")
    errors = list(state.get("errors") or [])

    try:
        llm = get_llm()
        prompt = _PROMPT.format(question=question)
        result = llm.invoke(prompt)
        raw = result.content if hasattr(result, "content") else str(result)

        # Parse JSON — strip markdown fences if present
        raw = raw.strip()
        if raw.startswith("```"):
            raw = "\n".join(
                line for line in raw.splitlines()
                if not line.strip().startswith("```")
            ).strip()

        parsed = json.loads(raw)
        base = {
            "intent": parsed.get("intent", "research"),
            "entities": parsed.get("entities") or [],
            "time_range": parsed.get("time_range"),
            "needs_relationships": bool(parsed.get("needs_relationships", False)),
            "needs_aggregation": bool(parsed.get("needs_aggregation", False)),
        }
    except Exception as exc:
        logger.warning("analyze_query LLM parse failed: %s", exc)
        errors.append(f"analyze_query: {exc}")
        base = {
            "intent": "research",
            "entities": [],
            "time_range": None,
            "needs_relationships": False,
            "needs_aggregation": False,
        }

    # Apply deterministic rules on top of LLM output
    partial_state = {**state, **base}
    rule_updates = apply_analysis_rules(partial_state)
    base.update(rule_updates)

    if errors:
        base["errors"] = errors
    return base
