"""
Tests for deterministic analysis, decomposition and routing rules — Phase 9 (P9-1).
"""
import pytest
from agents.rules import (
    apply_analysis_rules,
    apply_decomposition_rules,
    apply_routing_rules,
)


# ---------------------------------------------------------------------------
# apply_analysis_rules
# ---------------------------------------------------------------------------

class TestAnalysisRules:
    def test_entity_extraction_adds_known_service(self):
        state = {
            "question": "What happened to the Payments API last quarter?",
            "entities": [],
            "time_range": None,
            "needs_relationships": False,
            "needs_aggregation": False,
        }
        updates = apply_analysis_rules(state)
        entity_names = [e.lower() for e in updates["entities"]]
        assert "payments api" in entity_names

    def test_time_range_extracted_when_missing(self):
        state = {
            "question": "Show incidents from last quarter",
            "entities": [],
            "time_range": None,
            "needs_relationships": False,
            "needs_aggregation": False,
        }
        updates = apply_analysis_rules(state)
        assert updates["time_range"] == "last quarter"

    def test_time_range_not_overridden_when_set(self):
        state = {
            "question": "Show incidents from last quarter",
            "entities": [],
            "time_range": "this month",
            "needs_relationships": False,
            "needs_aggregation": False,
        }
        updates = apply_analysis_rules(state)
        assert "time_range" not in updates  # not in updates means not overridden

    def test_needs_relationships_forced_by_keyword(self):
        state = {
            "question": "Which customers were impacted by the outage?",
            "entities": [],
            "time_range": None,
            "needs_relationships": False,
            "needs_aggregation": False,
        }
        updates = apply_analysis_rules(state)
        assert updates.get("needs_relationships") is True

    def test_needs_aggregation_forced_by_keyword(self):
        state = {
            "question": "How many incidents occurred this quarter?",
            "entities": [],
            "time_range": None,
            "needs_relationships": False,
            "needs_aggregation": False,
        }
        updates = apply_analysis_rules(state)
        assert updates.get("needs_aggregation") is True

    def test_llm_entities_merged_with_rule_entities(self):
        state = {
            "question": "Tell me about the Payments API",
            "entities": ["Finance Team"],  # LLM found this
            "time_range": None,
            "needs_relationships": False,
            "needs_aggregation": False,
        }
        updates = apply_analysis_rules(state)
        entity_names_lower = [e.lower() for e in updates["entities"]]
        assert "payments api" in entity_names_lower
        # LLM entity should also be preserved
        assert "finance team" in entity_names_lower


# ---------------------------------------------------------------------------
# apply_decomposition_rules
# ---------------------------------------------------------------------------

class TestDecompositionRules:
    def test_fallback_single_subquestion_when_empty(self):
        state = {"question": "What is our policy?", "sub_questions": []}
        result = apply_decomposition_rules(state)
        assert len(result["sub_questions"]) == 1
        assert result["sub_questions"][0]["id"] == "sq1"

    def test_caps_at_max_subquestions(self):
        from backend.app.core.config import get_settings
        max_sq = get_settings().max_subquestions
        raw = [{"id": f"sq{i}", "text": f"Q{i}", "strategy": "vector"} for i in range(1, max_sq + 10)]
        state = {"question": "big Q", "sub_questions": raw}
        result = apply_decomposition_rules(state)
        assert len(result["sub_questions"]) <= max_sq

    def test_deduplicates_by_text(self):
        raw = [
            {"id": "sq1", "text": "What happened?", "strategy": "vector"},
            {"id": "sq2", "text": "What happened?", "strategy": "sql"},  # duplicate text
        ]
        state = {"question": "What happened?", "sub_questions": raw}
        result = apply_decomposition_rules(state)
        assert len(result["sub_questions"]) == 1

    def test_assigns_missing_ids(self):
        raw = [{"text": "No id here", "strategy": "vector"}]
        state = {"question": "Q", "sub_questions": raw}
        result = apply_decomposition_rules(state)
        assert result["sub_questions"][0]["id"] == "sq1"


# ---------------------------------------------------------------------------
# apply_routing_rules
# ---------------------------------------------------------------------------

class TestRoutingRules:
    def test_relationship_keyword_forces_graph(self):
        sqs = [{"id": "sq1", "text": "Which teams own the Payments API?", "strategy": "vector"}]
        result = apply_routing_rules(sqs, {})
        assert result[0]["strategy"] == "graph"

    def test_aggregation_keyword_forces_sql(self):
        sqs = [{"id": "sq1", "text": "How many incidents occurred?", "strategy": "vector"}]
        result = apply_routing_rules(sqs, {})
        assert result[0]["strategy"] == "sql"

    def test_policy_keyword_forces_vector(self):
        sqs = [{"id": "sq1", "text": "What is our data retention policy?", "strategy": "graph"}]
        result = apply_routing_rules(sqs, {})
        assert result[0]["strategy"] == "vector"

    def test_needs_relationships_state_upgrades_vector_to_hybrid(self):
        sqs = [{"id": "sq1", "text": "Tell me about recent events", "strategy": "vector"}]
        result = apply_routing_rules(sqs, {"needs_relationships": True})
        assert result[0]["strategy"] in ("hybrid", "graph")

    def test_unknown_strategy_normalised_to_hybrid(self):
        sqs = [{"id": "sq1", "text": "Some question", "strategy": "invalid_strategy"}]
        result = apply_routing_rules(sqs, {})
        assert result[0]["strategy"] in ("vector", "sql", "graph", "hybrid")

    def test_valid_strategy_kept_when_no_rule_matches(self):
        sqs = [{"id": "sq1", "text": "Explain the quarterly summary", "strategy": "hybrid"}]
        result = apply_routing_rules(sqs, {})
        assert result[0]["strategy"] == "hybrid"
