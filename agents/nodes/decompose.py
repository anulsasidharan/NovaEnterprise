"""
Decompose node — Phase 10 (P10-3).

Splits a complex question into ≤ MAX_SUBQUESTIONS sub-questions, each with
an initial strategy hint.

For simple questions the node returns a single sub-question (the full
question text) with strategy "vector".

Deterministic post-processing via apply_decomposition_rules() and
apply_routing_rules() ensures the list is capped, deduplicated, and
each sub-question has a valid strategy.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from backend.app.core.config import get_settings
from backend.app.core.llm import get_llm
from backend.app.schemas.common import ResearchState
from agents.rules import apply_decomposition_rules, apply_routing_rules

logger = logging.getLogger(__name__)

_PROMPT = """Break the following research question into at most {max_sq} focused
sub-questions that can each be answered by ONE of these retrieval strategies:
  vector — search documents by meaning
  sql    — query the database (counts, filters, joins)
  graph  — traverse entity relationships
  hybrid — combine document search with graph traversal

Return a JSON object with a "sub_questions" array.  Each element:
  {{
    "id":       "sq1",
    "text":     "...",
    "strategy": "vector"|"sql"|"graph"|"hybrid"
  }}

Question: {question}
Entities: {entities}
Time range: {time_range}
Needs relationships: {needs_relationships}
Complexity: {complexity}

JSON:"""


def decompose(state: ResearchState) -> dict[str, Any]:
    """
    LangGraph node: set state["sub_questions"].

    For simple questions: skip LLM and return a single sub-question.
    For moderate/complex: ask LLM then apply deterministic rules.
    """
    errors = list(state.get("errors") or [])
    complexity = state.get("complexity", "simple")
    question = state.get("question", "")
    max_sq = get_settings().max_subquestions

    if complexity == "simple":
        raw_sub_questions = [{"id": "sq1", "text": question, "strategy": "vector"}]
    else:
        try:
            llm = get_llm()
            prompt = _PROMPT.format(
                max_sq=max_sq,
                question=question,
                entities=state.get("entities", []),
                time_range=state.get("time_range"),
                needs_relationships=state.get("needs_relationships", False),
                complexity=complexity,
            )
            result = llm.invoke(prompt)
            raw = result.content if hasattr(result, "content") else str(result)
            raw = raw.strip()
            if raw.startswith("```"):
                raw = "\n".join(
                    l for l in raw.splitlines() if not l.strip().startswith("```")
                ).strip()
            parsed = json.loads(raw)
            raw_sub_questions = parsed.get("sub_questions") or []
        except Exception as exc:
            logger.warning("decompose LLM failed: %s", exc)
            errors.append(f"decompose: {exc}")
            raw_sub_questions = [{"id": "sq1", "text": question, "strategy": "vector"}]

    # Apply deterministic decomposition rules (cap, dedup, fill ids)
    partial = {**state, "sub_questions": raw_sub_questions}
    decomp_result = apply_decomposition_rules(partial)
    sub_questions = decomp_result["sub_questions"]

    # Apply routing rules (strategy overrides based on keywords)
    sub_questions = apply_routing_rules(sub_questions, state)

    logger.debug(
        "decompose: complexity=%s, %d sub-questions: %s",
        complexity,
        len(sub_questions),
        [sq["id"] for sq in sub_questions],
    )

    result_dict: dict[str, Any] = {"sub_questions": sub_questions}
    if errors:
        result_dict["errors"] = errors
    return result_dict
