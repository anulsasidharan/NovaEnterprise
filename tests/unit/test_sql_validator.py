"""The SQL validator is the safety boundary of the SQL agent."""

from __future__ import annotations

import pytest

from rag.sql_retrieval import TEMPLATES, choose_template, run_read_only, run_template, validate_sql


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE incidents",
        "UPDATE customers SET tier='smb'",
        "DELETE FROM decisions",
        "INSERT INTO teams (id, name) VALUES ('x','y')",
        "SELECT * FROM incidents; DROP TABLE incidents",
        "SELECT * FROM users",
        "SELECT * FROM incidents -- comment",
        "PRAGMA table_info(incidents)",
        "",
    ],
)
def test_rejects_unsafe_statements(sql):
    assert not validate_sql(sql).ok


def test_accepts_select_and_adds_limit():
    check = validate_sql("SELECT incident_number FROM incidents WHERE severity = 'sev1'")
    assert check.ok
    assert check.sql.upper().endswith("LIMIT 50")
    assert check.tables == ["incidents"]


def test_caps_existing_limit():
    check = validate_sql("SELECT name FROM customers LIMIT 5000")
    assert check.ok and "LIMIT 50" in check.sql


def test_join_tables_all_allowlisted():
    check = validate_sql("SELECT c.name FROM incident_customers ic JOIN customers c ON c.id = ic.customer_id")
    assert check.ok and check.tables == ["customers", "incident_customers"]


async def test_run_read_only_executes_select():
    result = await run_read_only(
        "SELECT incident_number FROM incidents WHERE service_id = 'svc-payments-api'"
    )
    assert result.error is None
    assert {r["incident_number"] for r in result.rows} >= {"INC-2031", "INC-2044", "INC-2058"}


async def test_run_read_only_returns_error_not_exception():
    result = await run_read_only("SELECT nonexistent_column FROM incidents")
    assert result.error is not None and result.rows == []


@pytest.mark.parametrize(
    ("question", "template"),
    [
        ("What incidents occurred for Payments API last quarter?", "incidents_for_service_period"),
        ("Which customers were impacted by the Payments API?", "customers_impacted_by_service_period"),
        ("Which team owns the Payments API?", "owning_team_for_service"),
        ("What decisions were taken to prevent recurrence?", "decisions_for_service_period"),
        ("How many incidents happened per service this year?", "incident_count_by_service_period"),
    ],
)
def test_template_selection(question, template):
    assert choose_template(question) == template


async def test_templates_are_valid_and_run():
    for name in TEMPLATES:
        result = await run_template(
            name,
            service="Payments API",
            customer="Acme Logistics",
            team="Payments Platform",
            start="2026-04-01",
            end="2026-07-01",
        )
        assert result.error is None, f"{name}: {result.error}"
        assert "'Payments API'" in result.sql or ":service" not in TEMPLATES[name]
