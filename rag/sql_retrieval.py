"""Safe, constrained SQL retrieval.

TEACHING POINT: a "SQL agent" is dangerous if it can run anything. We
(1) describe an allowlisted, read-only schema to the model,
(2) validate the generated statement (single SELECT, allowed tables only, no DDL/DML),
(3) force a LIMIT, and (4) execute with a read-only session.
When no real LLM is configured we fall back to parameterised template queries
keyed by what the sub-question asks for, so the workflow stays demonstrable offline.

PRODUCTION EXTENSION: run these queries through a database role that only has
SELECT on views (never on base tables) and log every statement.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text

from app.core.config import settings
from app.core.database import session_scope

ALLOWED_TABLES = {
    "customers",
    "customer_services",
    "services",
    "teams",
    "employees",
    "projects",
    "incidents",
    "incident_customers",
    "tickets",
    "decisions",
    "decision_incidents",
}

SCHEMA_DESCRIPTION = """
customers(id, name, industry, tier, region, arr, status, since)
services(id, name, slug, tier, owning_team_id -> teams.id, status)
customer_services(customer_id -> customers.id, service_id -> services.id)
teams(id, name, lead_employee_id -> employees.id, member_count, focus)
employees(id, name, title, team_id -> teams.id, email)
projects(id, name, status, team_id -> teams.id, start_date, target_date, summary)
incidents(id, incident_number, title, severity, service_id -> services.id, started_at, resolved_at, root_cause, impact_summary, status)
incident_customers(incident_id -> incidents.id, customer_id -> customers.id, impact_minutes)
tickets(id, ticket_number, customer_id -> customers.id, service_id, incident_id, subject, status, created_at)
decisions(id, decision_number, title, status, decided_at, summary, rationale, owner_team_id -> teams.id)
decision_incidents(decision_id -> decisions.id, incident_id -> incidents.id)
Dates are ISO strings (YYYY-MM-DD...). Severities: sev1..sev4. Use JOINs, never subqueries with writes.
""".strip()

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|attach|detach|pragma|vacuum|replace|exec|execute|copy|merge|call)\b",
    re.I,
)
_TABLE_REF = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.I)


@dataclass
class SqlValidation:
    ok: bool
    reason: str = ""
    tables: list[str] = field(default_factory=list)
    sql: str = ""


def validate_sql(sql: str, row_limit: int | None = None) -> SqlValidation:
    """Return a validated, LIMIT-ed statement or a rejection reason."""
    limit = row_limit or settings.sql_row_limit
    cleaned = (sql or "").strip().rstrip(";").strip()
    if not cleaned:
        return SqlValidation(False, "empty statement")
    if ";" in cleaned:
        return SqlValidation(False, "multiple statements are not allowed")
    if "--" in cleaned or "/*" in cleaned:
        return SqlValidation(False, "comments are not allowed")
    if not re.match(r"^(select|with)\b", cleaned, re.I):
        return SqlValidation(False, "only SELECT statements are allowed")
    if FORBIDDEN.search(cleaned):
        return SqlValidation(False, "statement contains a forbidden keyword")
    tables = sorted({t.lower() for t in _TABLE_REF.findall(cleaned)})
    unknown = [t for t in tables if t not in ALLOWED_TABLES]
    if unknown:
        return SqlValidation(False, f"table(s) not allowed: {', '.join(unknown)}")
    if not tables:
        return SqlValidation(False, "no table referenced")
    if not re.search(r"\blimit\s+\d+", cleaned, re.I):
        cleaned = f"{cleaned} LIMIT {limit}"
    else:
        cleaned = re.sub(
            r"\blimit\s+(\d+)", lambda m: f"LIMIT {min(int(m.group(1)), limit)}", cleaned, flags=re.I
        )
    return SqlValidation(True, "", tables, cleaned)


@dataclass
class SqlResult:
    sql: str
    tables: list[str]
    rows: list[dict[str, Any]]
    duration_ms: int
    error: str | None = None
    template: str | None = None

    @property
    def row_count(self) -> int:
        return len(self.rows)


async def run_read_only(sql: str, params: dict[str, Any] | None = None) -> SqlResult:
    """Validate and execute. Never raises for SQL errors - returns them for the UI."""
    check = validate_sql(sql)
    if not check.ok:
        return SqlResult(sql=sql, tables=[], rows=[], duration_ms=0, error=check.reason)
    started = time.perf_counter()
    try:
        async with session_scope() as db:
            result = await db.execute(text(check.sql), params or {})
            rows = [dict(zip(result.keys(), r, strict=False)) for r in result.fetchall()]
            await db.rollback()  # read-only: nothing to commit
        return SqlResult(
            sql=check.sql,
            tables=check.tables,
            rows=_jsonable(rows),
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
    except Exception as exc:  # noqa: BLE001 - surface the DB error to the UI, don't crash the graph
        return SqlResult(
            sql=check.sql,
            tables=check.tables,
            rows=[],
            duration_ms=int((time.perf_counter() - started) * 1000),
            error=str(exc)[:300],
        )


def _jsonable(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        out.append({k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()})
    return out


# --------------------------------------------------------------------------- #
# Template queries (deterministic fallback + teaching examples)
# --------------------------------------------------------------------------- #
TEMPLATES: dict[str, str] = {
    "incidents_for_service_period": (
        "SELECT i.incident_number, i.title, i.severity, i.started_at, i.status, i.root_cause, s.name AS service\n"
        "FROM incidents i JOIN services s ON s.id = i.service_id\n"
        "WHERE s.name = :service AND i.started_at >= :start AND i.started_at < :end\n"
        "ORDER BY i.started_at"
    ),
    "customers_impacted_by_service_period": (
        "SELECT DISTINCT c.name AS customer, c.tier, i.incident_number, i.started_at\n"
        "FROM incident_customers ic\n"
        "JOIN customers c ON c.id = ic.customer_id\n"
        "JOIN incidents i ON i.id = ic.incident_id\n"
        "JOIN services s ON s.id = i.service_id\n"
        "WHERE s.name = :service AND i.started_at >= :start AND i.started_at < :end\n"
        "ORDER BY c.name"
    ),
    "owning_team_for_service": (
        "SELECT s.name AS service, t.name AS team, e.name AS team_lead\n"
        "FROM services s JOIN teams t ON t.id = s.owning_team_id\n"
        "LEFT JOIN employees e ON e.id = t.lead_employee_id\n"
        "WHERE s.name = :service"
    ),
    "decisions_for_service_period": (
        "SELECT d.decision_number, d.title, d.status, d.decided_at, i.incident_number\n"
        "FROM decisions d\n"
        "JOIN decision_incidents di ON di.decision_id = d.id\n"
        "JOIN incidents i ON i.id = di.incident_id\n"
        "JOIN services s ON s.id = i.service_id\n"
        "WHERE s.name = :service AND i.started_at >= :start AND i.started_at < :end\n"
        "ORDER BY d.decision_number"
    ),
    "incident_count_by_service_period": (
        "SELECT s.name AS service, COUNT(i.id) AS incidents\n"
        "FROM incidents i JOIN services s ON s.id = i.service_id\n"
        "WHERE i.started_at >= :start AND i.started_at < :end\n"
        "GROUP BY s.name ORDER BY incidents DESC"
    ),
    "customers_for_service": (
        "SELECT c.name AS customer, c.tier, c.region\n"
        "FROM customer_services cs JOIN customers c ON c.id = cs.customer_id\n"
        "JOIN services s ON s.id = cs.service_id WHERE s.name = :service ORDER BY c.name"
    ),
    "incidents_for_customer": (
        "SELECT i.incident_number, i.title, i.severity, i.started_at, s.name AS service\n"
        "FROM incident_customers ic JOIN incidents i ON i.id = ic.incident_id\n"
        "JOIN customers c ON c.id = ic.customer_id JOIN services s ON s.id = i.service_id\n"
        "WHERE c.name = :customer ORDER BY i.started_at DESC"
    ),
    "team_members": (
        "SELECT e.name, e.title FROM employees e JOIN teams t ON t.id = e.team_id WHERE t.name = :team ORDER BY e.name"
    ),
}

FAR_PAST, FAR_FUTURE = "1900-01-01", "2999-01-01"


def choose_template(question: str) -> str:
    """Pick the template that best matches the wording of a sub-question."""
    q = question.lower()
    if "team" in q and ("member" in q or "who is in" in q):
        return "team_members"
    if "own" in q and ("team" in q or "who" in q):
        return "owning_team_for_service"
    if "decision" in q or "prevent" in q or "recurrence" in q or "adr" in q:
        return "decisions_for_service_period"
    if "impact" in q or "affected customer" in q or "which customers" in q:
        return "customers_impacted_by_service_period"
    if "how many" in q or "count" in q or "number of incidents" in q:
        return "incident_count_by_service_period"
    if "customer" in q and "use" in q:
        return "customers_for_service"
    if "incident" in q and "customer" in q and "service" not in q:
        return "incidents_for_customer"
    return "incidents_for_service_period"


def render_sql(template_sql: str, params: dict[str, Any]) -> str:
    """Substitute bound parameters for display only."""
    out = template_sql
    for key, value in params.items():
        out = out.replace(f":{key}", "'" + str(value).replace("'", "''") + "'")
    return out


async def run_template(
    name: str,
    *,
    service: str | None = None,
    customer: str | None = None,
    team: str | None = None,
    start: str | None = None,
    end: str | None = None,
) -> SqlResult:
    params = {
        "service": service or "",
        "customer": customer or "",
        "team": team or "",
        "start": start or FAR_PAST,
        "end": end or FAR_FUTURE,
    }
    sql = TEMPLATES[name]
    used = {k: v for k, v in params.items() if f":{k}" in sql}
    result = await run_read_only(sql, used)
    result.sql = render_sql(result.sql, used)
    result.template = name
    return result
