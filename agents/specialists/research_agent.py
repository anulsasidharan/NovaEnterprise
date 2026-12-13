"""Research Agent: breaks a complex question into ordered, answerable sub-questions."""

from __future__ import annotations

from typing import Any

from agents import rules
from agents.prompts import DECOMPOSE_SYSTEM
from agents.specialists.base import call_structured
from app.core.config import settings
from app.core.guardrails import wrap_untrusted
from app.schemas.research import Decomposition


class ResearchAgent:
    name = "research_agent"
    role = "Query decomposition"
    description = (
        "Splits a multi-part enterprise question into sub-questions and proposes a strategy for each."
    )
    tools: list[str] = []

    async def decompose(
        self, question: str, analysis: dict[str, Any], max_subquestions: int
    ) -> tuple[list[dict[str, Any]], dict[str, Any], int]:
        rule_based = rules.decompose(question, analysis, max_subquestions)
        if settings.llm_provider == "fake":
            return rule_based, {}, 0
        result, usage, ms = await call_structured(
            Decomposition,
            DECOMPOSE_SYSTEM,
            f"{wrap_untrusted(question, 'user_question')}\nEntities: {analysis.get('entities')}\nTime range: {analysis.get('time_range')}",
        )
        drafts = result.subquestions[:max_subquestions]
        if not drafts:
            return rule_based, usage, ms
        subquestions = []
        for idx, d in enumerate(drafts):
            # TEACHING POINT: rules sanity-check the model. A relationship question must not go to vector-only.
            strategy = d.strategy
            rule_strategy = rules.strategy_for(d.text, analysis)
            if rule_strategy in ("graph", "hybrid") and strategy == "vector":
                strategy = rule_strategy
            subquestions.append(
                {
                    "id": f"sq{idx + 1}",
                    "text": d.text.strip(),
                    "strategy": strategy,
                    "status": "pending",
                    "depends_on": [f"sq{idx}"] if idx else [],
                }
            )
        return subquestions, usage, ms
