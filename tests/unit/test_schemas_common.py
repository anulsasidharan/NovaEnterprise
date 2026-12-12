"""
Phase 5 (P5-3) — Evidence schema, SubQuestion, and ResearchState tests.
"""
import pytest
from pydantic import ValidationError

from backend.app.schemas.common import (
    Evidence,
    ResearchState,
    SourceTypeEnum,
    StrategyEnum,
    SubQuestion,
)


class TestEvidence:
    def test_valid_document_evidence(self):
        ev = Evidence(
            id="ev-001",
            source_type=SourceTypeEnum.document,
            locator="sample_data/documents/payments-postmortem.md",
            content="The Payments API experienced latency spikes in Q3.",
            score=0.92,
        )
        assert ev.id == "ev-001"
        assert ev.source_type == "document"
        assert ev.score == 0.92
        assert ev.metadata == {}

    def test_valid_sql_evidence(self):
        ev = Evidence(
            id="ev-002",
            source_type=SourceTypeEnum.sql,
            locator="SELECT * FROM incidents WHERE service='Payments API'",
            content='[{"id":"inc-001","title":"Q3 latency","severity":"P1"}]',
            score=1.0,
        )
        assert ev.source_type == "sql"

    def test_valid_graph_evidence(self):
        ev = Evidence(
            id="ev-003",
            source_type=SourceTypeEnum.graph,
            locator="(Service:svc-payments)-[:OWNED_BY]->(Team:team-payments)",
            content="Payments Team owns the Payments API service.",
        )
        assert ev.source_type == "graph"
        assert ev.score == 1.0  # default

    def test_score_out_of_range_raises(self):
        with pytest.raises(ValidationError):
            Evidence(
                id="ev-bad",
                source_type=SourceTypeEnum.document,
                locator="file.md",
                content="text",
                score=1.5,  # above max
            )

    def test_missing_required_field_raises(self):
        with pytest.raises(ValidationError):
            Evidence(id="ev-bad", source_type="document", score=0.5)  # missing locator + content

    def test_metadata_stores_arbitrary_data(self):
        ev = Evidence(
            id="ev-004",
            source_type=SourceTypeEnum.document,
            locator="file.md",
            content="text",
            metadata={"chunk_index": 3, "page": 2, "flagged": False},
        )
        assert ev.metadata["chunk_index"] == 3

    def test_evidence_serialises_to_dict(self):
        ev = Evidence(
            id="ev-005",
            source_type=SourceTypeEnum.sql,
            locator="SELECT 1",
            content="1",
        )
        d = ev.model_dump()
        assert d["source_type"] == "sql"


class TestSubQuestion:
    def test_valid_sub_question(self):
        sq = SubQuestion(
            id="sq1",
            text="Which customers were impacted?",
            strategy=StrategyEnum.graph,
        )
        assert sq.strategy == "graph"
        assert sq.evidence == []
        assert sq.answered is False

    def test_sub_question_with_evidence(self):
        ev = Evidence(
            id="ev-001",
            source_type=SourceTypeEnum.graph,
            locator="node-id",
            content="text",
        )
        sq = SubQuestion(
            id="sq2",
            text="What teams own the service?",
            strategy=StrategyEnum.graph,
            evidence=[ev],
            answered=True,
        )
        assert len(sq.evidence) == 1
        assert sq.answered is True

    def test_invalid_strategy_raises(self):
        with pytest.raises(ValidationError):
            SubQuestion(id="sq3", text="text", strategy="random_walk")


class TestStrategyEnum:
    def test_all_values(self):
        assert StrategyEnum.vector == "vector"
        assert StrategyEnum.sql == "sql"
        assert StrategyEnum.graph == "graph"
        assert StrategyEnum.hybrid == "hybrid"

    def test_from_string(self):
        assert StrategyEnum("sql") == StrategyEnum.sql


class TestResearchState:
    def test_state_is_a_typed_dict(self):
        state: ResearchState = {
            "session_id": "sess-001",
            "question": "Which customers were impacted?",
            "intent": "incident_investigation",
            "entities": ["Payments API"],
            "time_range": "last quarter",
            "needs_relationships": True,
            "needs_aggregation": False,
            "complexity": "complex",
            "sub_questions": [],
            "evidence": [],
            "strategies_used": ["graph", "sql"],
            "corrective_rounds": 0,
            "verification_ratio": 0.9,
            "answer": "Three incidents were found [1].",
            "citation_valid": True,
            "invalid_citations": [],
            "errors": [],
        }
        assert state["complexity"] == "complex"
        assert state["citation_valid"] is True

    def test_partial_state_is_valid(self):
        # ResearchState is total=False, so partial dicts are allowed
        state: ResearchState = {
            "session_id": "sess-002",
            "question": "What is our data retention policy?",
        }
        assert state["session_id"] == "sess-002"
