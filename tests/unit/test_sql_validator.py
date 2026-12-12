"""
SQL injection validator tests — Phase 7 (P7-1).

The source of truth for validate_sql() is rag/sql_retrieval.py.  These 8 tests
confirm that the read-only allowlist enforced by the validator is correctly wired
into the guardrails surface exposed by backend/app/core/guardrails.py.

F7: SQL retrieval restricted to a read-only allowlist.
"""
import pytest

from backend.app.core.guardrails import validate_sql, ALLOWED_TABLES


class TestSQLValidatorAllowlist:
    """P7-1: Read-only allowlist enforcement."""

    def test_plain_select_passes(self):
        validate_sql("SELECT id, title FROM incidents")

    def test_select_with_where_passes(self):
        validate_sql("SELECT * FROM incidents WHERE service = 'Payments API'")

    def test_select_with_join_passes(self):
        validate_sql(
            "SELECT c.id, c.name FROM customers c "
            "JOIN incident_customers ic ON c.id = ic.customer_id "
            "WHERE ic.incident_id = 'inc-001'"
        )

    def test_insert_blocked(self):
        with pytest.raises(ValueError, match="SELECT"):
            validate_sql("INSERT INTO incidents (id) VALUES ('x')")

    def test_update_blocked(self):
        with pytest.raises(ValueError, match="SELECT"):
            validate_sql("UPDATE incidents SET status = 'open' WHERE id = 'x'")

    def test_delete_blocked(self):
        with pytest.raises(ValueError, match="SELECT"):
            validate_sql("DELETE FROM incidents WHERE id = 'x'")

    def test_drop_blocked(self):
        with pytest.raises(ValueError, match="SELECT"):
            validate_sql("DROP TABLE incidents")

    def test_semicolon_chaining_blocked(self):
        with pytest.raises(ValueError, match="semicolon"):
            validate_sql("SELECT id FROM incidents; DROP TABLE incidents")

    def test_disallowed_table_blocked(self):
        with pytest.raises(ValueError, match="allowed schema"):
            validate_sql("SELECT * FROM users")

    def test_allowed_tables_constant_is_non_empty(self):
        assert len(ALLOWED_TABLES) > 0

    def test_all_allowed_tables_pass_validation(self):
        for table in ALLOWED_TABLES:
            validate_sql(f"SELECT * FROM {table}")
