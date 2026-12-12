"""
Tests for rag/graph_store.py — P6-3.

Covers:
- Graph is seeded with the correct number of nodes and edges
- Typed traversals return Evidence objects
- Cypher strings are returned alongside results
- Each traversal is source_type=graph
"""
import pytest

from rag.graph_store import InMemoryGraphStore, reset_graph_store
from backend.app.schemas.common import SourceTypeEnum


@pytest.fixture(autouse=True)
def fresh_store():
    reset_graph_store()
    yield
    reset_graph_store()


@pytest.fixture
def store():
    return InMemoryGraphStore()


class TestGraphSeeding:
    def test_node_counts(self, store):
        s = store.stats()
        assert s["nodes"] >= 85
        assert s["edges"] >= 50

    def test_service_nodes_exist(self, store):
        services = store.get_nodes_by_label("Service")
        names = {s.name for s in services}
        assert "Payments API" in names
        assert "Identity Service" in names
        assert len(services) == 8

    def test_team_nodes_exist(self, store):
        teams = store.get_nodes_by_label("Team")
        assert len(teams) == 6

    def test_customer_nodes_exist(self, store):
        customers = store.get_nodes_by_label("Customer")
        assert len(customers) == 10

    def test_incident_nodes_exist(self, store):
        incidents = store.get_nodes_by_label("Incident")
        assert len(incidents) == 12


class TestTypedTraversals:
    def test_get_service_customers_payments(self, store):
        evidence, cypher = store.get_service_customers("Payments API")
        assert len(evidence) >= 3
        assert all(e.source_type == SourceTypeEnum.graph for e in evidence)
        # All results should mention customer names
        contents = " ".join(e.content for e in evidence)
        assert "Acme Corp" in contents or "cust" in contents.lower()

    def test_get_service_customers_returns_cypher(self, store):
        evidence, cypher = store.get_service_customers("Payments API")
        assert "MATCH" in cypher
        assert "IMPACTED" in cypher
        assert "Payments API" in cypher

    def test_get_service_owners_payments(self, store):
        evidence, cypher = store.get_service_owners("Payments API")
        assert len(evidence) >= 1
        assert all(e.source_type == SourceTypeEnum.graph for e in evidence)
        contents = " ".join(e.content for e in evidence)
        assert "Payments Team" in contents

    def test_get_service_owners_returns_cypher(self, store):
        evidence, cypher = store.get_service_owners("Payments API")
        assert "MATCH" in cypher
        assert "OWNED_BY" in cypher

    def test_get_service_incidents_payments(self, store):
        evidence, cypher = store.get_service_incidents("Payments API")
        # 3 incidents: inc-001, inc-004, inc-008
        assert len(evidence) == 3
        assert all(e.source_type == SourceTypeEnum.graph for e in evidence)

    def test_get_related_decisions_payments(self, store):
        evidence, cypher = store.get_related_decisions("Payments API")
        assert len(evidence) >= 1
        assert all(e.source_type == SourceTypeEnum.graph for e in evidence)
        contents = " ".join(e.content for e in evidence)
        assert "circuit" in contents.lower() or "postmortem" in contents.lower()

    def test_unknown_service_returns_empty(self, store):
        evidence, cypher = store.get_service_customers("Nonexistent Service XYZ")
        assert evidence == []
        assert "Nonexistent Service XYZ" in cypher

    def test_evidence_fields_complete(self, store):
        evidence, _ = store.get_service_owners("Payments API")
        for ev in evidence:
            assert ev.id
            assert ev.source_type == SourceTypeEnum.graph
            assert ev.locator
            assert ev.content
            assert 0.0 <= ev.score <= 1.0


class TestGetNode:
    def test_get_existing_node(self, store):
        node = store.get_node("svc-payments")
        assert node is not None
        assert node.name == "Payments API"
        assert node.label == "Service"

    def test_get_nonexistent_node(self, store):
        node = store.get_node("does-not-exist")
        assert node is None
