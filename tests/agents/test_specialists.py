"""Each specialist agent in isolation (fake provider)."""

from __future__ import annotations

from agents.nodes.common import entity_dictionary
from agents.specialists import (
    AnswerSynthesisAgent,
    EvidenceVerificationAgent,
    GraphAgent,
    ResearchAgent,
    ResearchSupervisorAgent,
    SQLAgent,
)
from agents.specialists.verification_agent import deterministic_verify
from tests.conftest import CANONICAL_QUESTION


async def test_supervisor_analysis_and_complexity():
    dictionary = await entity_dictionary()
    analysis, extra, usage, _ = await ResearchSupervisorAgent().analyze(CANONICAL_QUESTION, dictionary)
    assert any(e["name"] == "Payments API" for e in analysis["entities"])
    assert extra["time_range"]["start"].endswith("-01")
    assert extra["suspicious"] is False
    level, reason, _, _ = await ResearchSupervisorAgent().assess_complexity(CANONICAL_QUESTION, analysis)
    assert level == "complex" and reason


async def test_research_agent_decomposition():
    dictionary = await entity_dictionary()
    analysis, _, _, _ = await ResearchSupervisorAgent().analyze(CANONICAL_QUESTION, dictionary)
    subs, _, _ = await ResearchAgent().decompose(CANONICAL_QUESTION, analysis, 4)
    assert len(subs) == 4 and subs[0]["id"] == "sq1"
    plan, _, _ = await ResearchSupervisorAgent().plan(CANONICAL_QUESTION, subs)
    assert len(plan["steps"]) == 4


async def test_sql_agent_template_fallback():
    dictionary = await entity_dictionary()
    analysis, extra, _, _ = await ResearchSupervisorAgent().analyze(CANONICAL_QUESTION, dictionary)
    sq = {"id": "sq2", "text": "What incidents occurred for Payments API last quarter?", "strategy": "sql"}
    result, _, _ = await SQLAgent().run(sq, analysis, extra["time_range"])
    assert result.error is None and result.row_count == 3
    assert "'Payments API'" in result.sql and "LIMIT" in result.sql
    evidence = SQLAgent.to_evidence("sq2", result)
    assert evidence and evidence[0]["source_type"] == "sql" and "INC-2031" in evidence[0]["snippet"]


async def test_graph_agent_traversals():
    dictionary = await entity_dictionary()
    analysis, extra, _, _ = await ResearchSupervisorAgent().analyze(CANONICAL_QUESTION, dictionary)
    agent = GraphAgent()
    assert agent.choose_traversal("which teams own those services") == "owning_team"
    assert agent.choose_traversal("which customers were impacted") == "impacted_customers"
    assert agent.choose_traversal("what decisions prevent recurrence") == "decisions_for_service"
    traversal, result, _ = await agent.run(
        {"id": "sq3", "text": "Which teams own those services?"}, analysis, extra["time_range"]
    )
    assert traversal == "owning_team" and result.paths
    ev = GraphAgent.to_evidence("sq3", traversal, result)
    assert ev[0]["source_type"] == "graph" and "Payments Platform" in ev[0]["metadata"]["nodes"]


async def test_synthesis_and_verification():
    evidence = [
        {
            "id": "sql:sq2",
            "source_type": "sql",
            "title": "SQL result (3 rows from incidents, services)",
            "snippet": "incident_number=INC-2031",
            "score": 1.0,
            "metadata": {
                "locator": "sql:incidents",
                "subquestion_id": "sq2",
                "rows": [{"incident_number": "INC-2031", "title": "Payments API outage", "severity": "sev1"}],
            },
        },
        {
            "id": "doc#chunk0",
            "source_type": "document",
            "title": "ADR-014",
            "snippet": "Adopt PgBouncer connection pooling for the Payments API to address INC-2031.",
            "score": 0.8,
            "metadata": {"locator": "doc:adr-014#chunk0", "subquestion_id": "sq4"},
        },
    ]
    subs = [
        {"id": "sq2", "text": "What incidents occurred?"},
        {"id": "sq4", "text": "What decisions were taken?"},
    ]
    answer, _, _ = await AnswerSynthesisAgent().synthesize(CANONICAL_QUESTION, subs, evidence, [])
    assert "[1]" in answer["text"] and "[2]" in answer["text"]
    assert [c["label"] for c in answer["citations"]] == ["1", "2"]
    verification, _, _ = await EvidenceVerificationAgent().verify(answer, evidence)
    assert verification["supported_ratio"] > 0
    bad = deterministic_verify("Borealis Bank churned in 2024 [1].", answer["citations"], evidence)
    assert bad["claims"][0]["supported"] is False
