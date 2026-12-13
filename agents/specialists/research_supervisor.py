"""Research Supervisor Agent: understands the question, judges complexity, plans retrieval strategies."""

from __future__ import annotations

from typing import Any

from agents import rules
from agents.prompts import ANALYZE_SYSTEM, COMPLEXITY_SYSTEM, ROUTE_SYSTEM
from agents.specialists.base import call_structured
from app.core.config import settings
from app.core.guardrails import scan_for_injection, wrap_untrusted
from app.schemas.research import ComplexityAssessment, QueryAnalysis, RetrievalPlan
from rag.entity_extraction import EntityDictionary
from rag.time_ranges import resolve_time_range


class ResearchSupervisorAgent:
    name = "research_supervisor"
    role = "Orchestrator"
    description = "Understands the question, assesses complexity and decides which retrieval strategies (vector, SQL, graph) are needed."
    tools: list[str] = []

    async def analyze(
        self, question: str, dictionary: EntityDictionary
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], int]:
        scan = scan_for_injection(question)
        rule_based = rules.analyze_question(question, dictionary)
        result, usage, ms = await call_structured(
            QueryAnalysis, ANALYZE_SYSTEM, wrap_untrusted(question, "user_question")
        )
        analysis = result.model_dump()
        # TEACHING POINT: dictionary matching is authoritative for known entities; the LLM adds intent/recall.
        analysis["entities"] = rule_based["entities"] or analysis["entities"]
        analysis["time_range"] = rule_based["time_range"] or analysis.get("time_range")
        analysis["requires_relationships"] = bool(
            analysis.get("requires_relationships") or rule_based["requires_relationships"]
        )
        analysis["requires_aggregation"] = bool(
            analysis.get("requires_aggregation") or rule_based["requires_aggregation"]
        )
        if settings.llm_provider == "fake":
            analysis["intent"] = rule_based["intent"]
        time_range = resolve_time_range(analysis.get("time_range"))
        # TEACHING POINT: only report a time range the retrieval layer actually understood.
        # Otherwise the UI shows a phrase the model invented that no query filtered on.
        if time_range is None:
            analysis["time_range"] = None
        return (
            analysis,
            {"suspicious": scan.suspicious, "findings": scan.findings, "risk_score": scan.risk_score}
            | {"time_range": time_range.to_dict() if time_range else None},
            usage,
            ms,
        )

    async def assess_complexity(
        self, question: str, analysis: dict[str, Any]
    ) -> tuple[str, str, dict[str, Any], int]:
        rule_level, rule_reason = rules.assess_complexity(question, analysis)
        result, usage, ms = await call_structured(
            ComplexityAssessment, COMPLEXITY_SYSTEM, wrap_untrusted(question, "user_question")
        )
        if settings.llm_provider == "fake":
            return rule_level, rule_reason, usage, ms
        order = {"simple": 0, "moderate": 1, "complex": 2}
        # never let the model under-estimate a question the rules consider complex
        level = result.complexity if order[result.complexity] >= order[rule_level] else rule_level
        return level, result.reason or rule_reason, usage, ms

    async def plan(
        self, question: str, subquestions: list[dict[str, Any]]
    ) -> tuple[dict[str, Any], dict[str, Any], int]:
        rule_plan = rules.plan_from_subquestions(subquestions)
        if settings.llm_provider == "fake":
            return rule_plan, {}, 0
        listing = "\n".join(f"{sq['id']}: {sq['text']} (proposed: {sq['strategy']})" for sq in subquestions)
        result, usage, ms = await call_structured(
            RetrievalPlan,
            ROUTE_SYSTEM,
            f"Question: {wrap_untrusted(question, 'user_question')}\nSub-questions:\n{listing}",
        )
        steps = [
            s.model_dump() for s in result.steps if s.subquestion_id in {sq["id"] for sq in subquestions}
        ]
        return ({"steps": steps} if steps else rule_plan), usage, ms
