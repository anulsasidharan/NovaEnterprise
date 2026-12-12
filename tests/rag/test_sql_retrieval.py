"""
Tests for rag/sql_retrieval.py — P6-5.

Covers:
- validate_sql() rejects all dangerous SQL patterns
- SQL templates execute and return Evidence objects
- Results have source_type=sql
"""
import pytest

from rag.sql_retrieval import (
    validate_sql,
    SQLRetriever,
    reset_sql_retriever,
    ALLOWED_TABLES,
)
from backend.app.schemas.common import SourceTypeEnum


@pytest.fixture(autouse=True)
def fresh_retriever():
    reset_sql_retriever()
    yield
    reset_sql_retriever()


@pytest.fixture
def retriever():
    return SQLRetriever()


# ---------------------------------------------------------------------------
# validate_sql
# ---------------------------------------------------------------------------

class TestValidateSQL:
    def test_valid_select_passes(self):
        validate_sql("SELECT id, title FROM incidents WHERE service = 'Payments API'")

    def test_select_with_join_passes(self):
        validate_sql(
            "SELECT c.id FROM customers c JOIN incident_customers ic ON c.id = ic.customer_id"
        )

    def test_insert_blocked(self):
        with pytest.raises(ValueError, match="SELECT"):
            validate_sql("INSERT INTO incidents VALUES ('x', 'y')")

    def test_update_blocked(self):
        with pytest.raises(ValueError, match="SELECT"):
            validate_sql("UPDATE incidents SET status='open' WHERE id='inc-001'")

    def test_delete_blocked(self):
        with pytest.raises(ValueError, match="SELECT"):
            validate_sql("DELETE FROM incidents WHERE id='inc-001'")

    def test_drop_blocked(self):
        with pytest.raises(ValueError, match="SELECT"):
            validate_sql("DROP TABLE incidents")

    def test_create_blocked(self):
        with pytest.raises(ValueError, match="SELECT"):
            validate_sql("CREATE TABLE evil (data TEXT)")

    def test_semicolon_blocked(self):
        with pytest.raises(ValueError, match="semicolon"):
            validate_sql("SELECT id FROM incidents; DROP TABLE incidents")

    def test_disallowed_table_blocked(self):
        with pytest.raises(ValueError, match="allowed schema"):
            validate_sql("SELECT * FROM users")

    def test_disallowed_table_in_join_blocked(self):
        with pytest.raises(ValueError, match="allowed schema"):
            validate_sql(
                "SELECT i.id FROM incidents i JOIN secret_credentials c ON i.id = c.id"
            )

    def test_allowed_tables_all_pass(self):
        for table in ALLOWED_TABLES:
            validate_sql(f"SELECT * FROM {table}")

    def test_drop_in_body_blocked(self):
        with pytest.raises(ValueError, match="blocked keyword"):
            validate_sql("SELECT * FROM incidents WHERE title LIKE '%drop%something%'")


# ---------------------------------------------------------------------------
# SQLRetriever queries
# ---------------------------------------------------------------------------

class TestSQLRetrieverIncidents:
    def test_get_incidents_by_service(self, retriever):
        evidence = retriever.get_incidents_by_service("Payments API")
        assert len(evidence) == 3  # inc-001, inc-004, inc-008
        assert all(e.source_type == SourceTypeEnum.sql for e in evidence)

    def test_evidence_fields_complete(self, retriever):
        evidence = retriever.get_incidents_by_service("Payments API")
        for ev in evidence:
            assert ev.id
            assert ev.locator  # the SQL query
            assert ev.content
            assert ev.score == 1.0
            assert ev.metadata.get("incident_id")

    def test_no_results_for_unknown_service(self, retriever):
        evidence = retriever.get_incidents_by_service("Nonexistent Service XYZ")
        assert evidence == []

    def test_get_incidents_last_quarter(self, retriever):
        evidence = retriever.get_incidents_last_quarter(
            "Payments API",
            quarter_start="2024-01-01T00:00:00",
            quarter_end="2024-04-01T00:00:00",
        )
        # Only inc-004 (2024-01-22) is in Q1 2024
        assert len(evidence) == 1
        assert "outage" in evidence[0].content.lower()


class TestSQLRetrieverCustomers:
    def test_get_customers_by_incident(self, retriever):
        evidence = retriever.get_customers_by_incident("inc-001")
        assert len(evidence) == 3  # cust-001, cust-003, cust-007
        assert all(e.source_type == SourceTypeEnum.sql for e in evidence)
        names = " ".join(e.content for e in evidence)
        assert "Acme Corp" in names


class TestSQLRetrieverOpenIncidents:
    def test_get_open_incidents(self, retriever):
        evidence = retriever.get_open_incidents()
        # Only inc-012 is open in the seed data
        assert len(evidence) == 1
        assert "Data Pipeline" in evidence[0].content
