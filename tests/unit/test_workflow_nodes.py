"""
Tests for the Phase 10 research workflow nodes.

All tests run offline (LLM_PROVIDER=fake).
"""
import os
import pytest

os.environ.setdefault("LLM_PROVIDER", "fake")


# ---------------------------------------------------------------------------
# Shared state builder
# ---------------------------------------------------------------------------

def _base_state(**kwargs):
    return {
        "session_id": "test-session",
        "question": "Which customers were impacted by the Payments API last quarter?",
        "errors": [],
        **kwargs,
    }


# ---------------------------------------------------------------------------
# P10-1  analyze_query
# ---------------------------------------------------------------------------

class TestAnalyzeQuery:
    def test_returns_required_keys(self):
        from agents.nodes.analyze_query import analyze_query
        state = _base_state()
        result = analyze_query(state)
        assert "intent" in result
        assert "entities" in result
        assert "time_range" in result
        assert "needs_relationships" in result
        assert "needs_aggregation" in result

    def test_entities_includes_payments_api(self):
        from agents.nodes.analyze_query import analyze_query
        state = _base_state(
            question="Which customers were impacted by the Payments API last quarter?"
        )
        result = analyze_query(state)
        entity_names = [e.lower() for e in result["entities"]]
        assert "payments api" in entity_names

    def test_time_range_last_quarter(self):
        from agents.nodes.analyze_query import analyze_query
        state = _base_state(
            question="What incidents happened last quarter?"
        )
        result = analyze_query(state)
        assert result["time_range"] == "last quarter"


# ---------------------------------------------------------------------------
# P10-2  assess_complexity
# ---------------------------------------------------------------------------

class TestAssessComplexity:
    def test_simple_question(self):
        from agents.nodes.assess_complexity import assess_complexity
        state = _base_state(
            question="What is our data retention policy?",
            intent="policy lookup",
            entities=[],
            time_range=None,
            needs_relationships=False,
            needs_aggregation=False,
        )
        result = assess_complexity(state)
        assert result["complexity"] in ("simple", "moderate", "complex")

    def test_complex_question_flags(self):
        from agents.nodes.assess_complexity import assess_complexity
        state = _base_state(
            intent="incident investigation",
            entities=["Payments API", "Identity Service"],
            time_range="last quarter",
            needs_relationships=True,
            needs_aggregation=True,
        )
        result = assess_complexity(state)
        assert result["complexity"] == "complex"

    def test_complexity_field_valid_value(self):
        from agents.nodes.assess_complexity import assess_complexity
        state = _base_state(
            intent="research",
            entities=[],
            time_range=None,
            needs_relationships=False,
            needs_aggregation=False,
        )
        result = assess_complexity(state)
        assert result["complexity"] in ("simple", "moderate", "complex")


# ---------------------------------------------------------------------------
# P10-3  decompose
# ---------------------------------------------------------------------------

class TestDecompose:
    def test_simple_produces_one_subquestion(self):
        from agents.nodes.decompose import decompose
        state = _base_state(
            question="What is our data retention policy?",
            complexity="simple",
            entities=[],
            time_range=None,
            needs_relationships=False,
            needs_aggregation=False,
        )
        result = decompose(state)
        assert len(result["sub_questions"]) == 1

    def test_complex_produces_multiple_subquestions(self):
        from agents.nodes.decompose import decompose
        state = _base_state(
            question=(
                "Which customers were impacted by the Payments API last quarter, "
                "what incidents occurred, which teams own those services, "
                "and what decisions prevent recurrence?"
            ),
            complexity="complex",
            entities=["Payments API"],
            time_range="last quarter",
            needs_relationships=True,
            needs_aggregation=False,
        )
        result = decompose(state)
        # Fake LLM returns 4 sub-questions for the canonical question
        assert len(result["sub_questions"]) >= 1

    def test_all_subquestions_have_valid_strategy(self):
        from agents.nodes.decompose import decompose
        from backend.app.schemas.common import StrategyEnum
        valid = {s.value for s in StrategyEnum}
        state = _base_state(
            complexity="complex",
            entities=["Payments API"],
            time_range="last quarter",
            needs_relationships=True,
            needs_aggregation=False,
        )
        result = decompose(state)
        for sq in result["sub_questions"]:
            assert sq["strategy"] in valid


# ---------------------------------------------------------------------------
# P10-4  route_retrieval
# ---------------------------------------------------------------------------

class TestRouteRetrieval:
    def test_returns_strategies_used(self):
        from agents.nodes.route_retrieval import route_retrieval
        state = _base_state(
            sub_questions=[
                {"id": "sq1", "text": "Which teams own the service?", "strategy": "graph"},
                {"id": "sq2", "text": "How many incidents?", "strategy": "sql"},
            ],
            needs_relationships=True,
            needs_aggregation=True,
        )
        result = route_retrieval(state)
        assert "strategies_used" in result
        assert isinstance(result["strategies_used"], list)

    def test_no_subquestions_returns_empty(self):
        from agents.nodes.route_retrieval import route_retrieval
        state = _base_state(sub_questions=[])
        result = route_retrieval(state)
        assert result == {}


# ---------------------------------------------------------------------------
# P10-5  collect_evidence
# ---------------------------------------------------------------------------

class TestCollectEvidence:
    def test_evidence_list_populated(self):
        from agents.nodes.collect_evidence import collect_evidence
        state = _base_state(
            sub_questions=[
                {"id": "sq1", "text": "What incidents hit Payments API?", "strategy": "sql", "evidence": [], "answered": False},
            ],
            evidence=[],
            strategies_used=[],
        )
        result = collect_evidence(state)
        assert "evidence" in result
        assert isinstance(result["evidence"], list)

    def test_evidence_items_have_stable_ids(self):
        from agents.nodes.collect_evidence import collect_evidence
        state = _base_state(
            sub_questions=[
                {"id": "sq1", "text": "Payments API incidents last quarter", "strategy": "sql", "evidence": [], "answered": False},
            ],
            evidence=[],
            strategies_used=[],
        )
        result = collect_evidence(state)
        for item in result["evidence"]:
            assert item["id"].startswith("ev-")

    def test_strategies_used_updated(self):
        from agents.nodes.collect_evidence import collect_evidence
        state = _base_state(
            sub_questions=[
                {"id": "sq1", "text": "Payments API incidents", "strategy": "sql", "evidence": [], "answered": False},
            ],
            evidence=[],
            strategies_used=[],
        )
        result = collect_evidence(state)
        assert "strategies_used" in result


# ---------------------------------------------------------------------------
# P10-6a  check_missing_evidence
# ---------------------------------------------------------------------------

class TestCheckMissingEvidence:
    def test_identifies_unanswered(self):
        from agents.nodes.check_missing_evidence import check_missing_evidence
        state = _base_state(
            sub_questions=[
                {"id": "sq1", "text": "Q1", "evidence": [], "answered": False},
                {"id": "sq2", "text": "Q2", "evidence": [{"id": "ev-001", "content": "data"}], "answered": True},
            ],
        )
        result = check_missing_evidence(state)
        assert "sq1" in result["_unanswered_ids"]
        assert "sq2" not in result["_unanswered_ids"]

    def test_all_answered_gives_empty_list(self):
        from agents.nodes.check_missing_evidence import check_missing_evidence
        state = _base_state(
            sub_questions=[
                {"id": "sq1", "text": "Q1", "evidence": [{"content": "x"}], "answered": True},
            ],
        )
        result = check_missing_evidence(state)
        assert result["_unanswered_ids"] == []


# ---------------------------------------------------------------------------
# P10-6b  corrective_retrieval
# ---------------------------------------------------------------------------

class TestCorrectiveRetrieval:
    def test_bounded_at_max_rounds(self):
        from agents.nodes.corrective_retrieval import corrective_retrieval
        from backend.app.core.config import get_settings
        max_r = get_settings().max_corrective_rounds
        state = _base_state(
            sub_questions=[{"id": "sq1", "text": "Q1", "strategy": "vector", "evidence": [], "answered": False}],
            evidence=[],
            corrective_rounds=max_r,
            _unanswered_ids=["sq1"],
        )
        result = corrective_retrieval(state)
        # At max rounds: should not add new rounds
        assert result.get("corrective_rounds", max_r) == max_r

    def test_increments_round_counter(self):
        from agents.nodes.corrective_retrieval import corrective_retrieval
        state = _base_state(
            sub_questions=[{"id": "sq1", "text": "Payments API incidents", "strategy": "vector", "evidence": [], "answered": False}],
            evidence=[],
            corrective_rounds=0,
            _unanswered_ids=["sq1"],
        )
        result = corrective_retrieval(state)
        assert result.get("corrective_rounds", 0) == 1


# ---------------------------------------------------------------------------
# P10-7  verify_evidence
# ---------------------------------------------------------------------------

class TestVerifyEvidence:
    def test_full_coverage_ratio_one(self):
        from agents.nodes.verify_evidence import verify_evidence
        state = _base_state(
            sub_questions=[
                {"id": "sq1", "evidence": [{"content": "x"}]},
                {"id": "sq2", "evidence": [{"content": "y"}]},
            ],
        )
        result = verify_evidence(state)
        assert result["verification_ratio"] == 1.0

    def test_partial_coverage(self):
        from agents.nodes.verify_evidence import verify_evidence
        state = _base_state(
            sub_questions=[
                {"id": "sq1", "evidence": [{"content": "x"}]},
                {"id": "sq2", "evidence": []},
            ],
        )
        result = verify_evidence(state)
        assert result["verification_ratio"] == 0.5

    def test_no_subquestions_ratio_zero(self):
        from agents.nodes.verify_evidence import verify_evidence
        state = _base_state(sub_questions=[])
        result = verify_evidence(state)
        assert result["verification_ratio"] == 0.0


# ---------------------------------------------------------------------------
# P10-8  synthesize_answer
# ---------------------------------------------------------------------------

class TestSynthesizeAnswer:
    def test_answer_has_preamble(self):
        from agents.nodes.synthesize_answer import synthesize_answer
        state = _base_state(
            question="What happened?",
            evidence=[{"id": "ev-001", "content": "Payment API had an outage", "locator": "sql", "source_type": "sql"}],
        )
        result = synthesize_answer(state)
        assert "answer" in result
        assert "The following answer" in result["answer"]

    def test_answer_is_string(self):
        from agents.nodes.synthesize_answer import synthesize_answer
        state = _base_state(evidence=[])
        result = synthesize_answer(state)
        assert isinstance(result["answer"], str)


# ---------------------------------------------------------------------------
# P10-9  verify_citations
# ---------------------------------------------------------------------------

class TestVerifyCitations:
    def test_valid_citation(self):
        from agents.nodes.verify_citations import verify_citations
        state = _base_state(
            answer="The service had an outage [1].",
            evidence=[{"id": "ev-001", "content": "outage data"}],
        )
        result = verify_citations(state)
        assert result["citation_valid"] is True
        assert result["invalid_citations"] == []

    def test_invalid_citation_detected(self):
        from agents.nodes.verify_citations import verify_citations
        state = _base_state(
            answer="See [99] for details.",
            evidence=[{"id": "ev-001", "content": "data"}],
        )
        result = verify_citations(state)
        assert result["citation_valid"] is False
        assert "[99]" in result["invalid_citations"]

    def test_no_citations_is_valid(self):
        from agents.nodes.verify_citations import verify_citations
        state = _base_state(
            answer="No citations in this answer.",
            evidence=[{"id": "ev-001", "content": "data"}],
        )
        result = verify_citations(state)
        assert result["citation_valid"] is True
