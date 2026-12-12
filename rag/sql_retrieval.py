"""
SQL retrieval with templates and validate_sql() — Phase 6 (P6-5).

validate_sql(sql)     Check that a SQL string is safe to run:
                      - SELECT only (no DML/DDL)
                      - only references tables from the allowlisted schema
                      - no semicolons that could chain statements

SQLRetriever          Executes pre-defined SQL templates against an in-memory
                      SQLite database seeded with the NovaEnterprise sample data.
                      Returns Evidence objects with source_type="sql".

LLM-generated SQL is an optional addition (Phase 9) and must ALSO pass validate_sql()
before being executed.  Templates alone are always safe.
"""
from __future__ import annotations

import logging
import re
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Generator

from backend.app.schemas.common import Evidence, SourceTypeEnum

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# SQL safety validator
# ---------------------------------------------------------------------------

#: Tables that the RAG layer is allowed to read.
ALLOWED_TABLES: frozenset[str] = frozenset({
    "incidents",
    "services",
    "customers",
    "incident_customers",
    "decisions",
    "teams",
})

#: Keywords that must NOT appear in a validated query.
_BLOCKED_KEYWORDS = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|exec|execute|"
    r"grant|revoke|call|merge|replace|load|into|outfile|dumpfile)\b",
    re.IGNORECASE,
)

#: Only the SELECT keyword is permitted at the statement level.
_SELECT_ONLY = re.compile(r"^\s*select\b", re.IGNORECASE)


def validate_sql(sql: str) -> None:
    """
    Raise ValueError if `sql` violates the read-only SQL safety policy.

    Checks (in order):
    1. Must start with SELECT
    2. Must not contain blocked DML/DDL keywords
    3. Must not contain semicolons (prevents statement chaining)
    4. Must only reference tables from ALLOWED_TABLES

    Does NOT parse SQL — uses regex rules plus a table-name extraction heuristic.
    This is intentionally conservative: false positives (blocked safe queries) are
    acceptable; false negatives (allowed dangerous queries) are not.
    """
    stripped = sql.strip()

    if not _SELECT_ONLY.match(stripped):
        raise ValueError("SQL must begin with SELECT")

    if ";" in stripped:
        raise ValueError("SQL must not contain semicolons (prevents statement chaining)")

    if _BLOCKED_KEYWORDS.search(stripped):
        m = _BLOCKED_KEYWORDS.search(stripped)
        raise ValueError(f"SQL contains blocked keyword: '{m.group()}'")

    # Extract table names from FROM and JOIN clauses
    table_pattern = re.compile(
        r"\b(?:from|join)\s+(\w+)",
        re.IGNORECASE,
    )
    referenced = {m.group(1).lower() for m in table_pattern.finditer(stripped)}
    disallowed = referenced - ALLOWED_TABLES
    if disallowed:
        raise ValueError(
            f"SQL references tables not in the allowed schema: {disallowed}. "
            f"Allowed: {ALLOWED_TABLES}"
        )


# ---------------------------------------------------------------------------
# SQL templates
# ---------------------------------------------------------------------------

_TEMPLATES: dict[str, str] = {
    "incidents_by_service": """
        SELECT i.id, i.title, i.service, i.severity, i.status,
               i.started_at, i.resolved_at
        FROM incidents i
        WHERE lower(i.service) = lower(:service)
        ORDER BY i.started_at DESC
    """,
    "incidents_last_quarter": """
        SELECT i.id, i.title, i.service, i.severity, i.status,
               i.started_at, i.resolved_at
        FROM incidents i
        WHERE lower(i.service) = lower(:service)
          AND i.started_at >= :quarter_start
          AND i.started_at < :quarter_end
        ORDER BY i.started_at DESC
    """,
    "customers_by_incident": """
        SELECT c.id, c.name, c.tier
        FROM customers c
        JOIN incident_customers ic ON c.id = ic.customer_id
        WHERE ic.incident_id = :incident_id
    """,
    "incidents_affecting_customer": """
        SELECT i.id, i.title, i.service, i.severity, i.status
        FROM incidents i
        JOIN incident_customers ic ON i.id = ic.incident_id
        WHERE ic.customer_id = :customer_id
        ORDER BY i.started_at DESC
    """,
    "open_incidents": """
        SELECT i.id, i.title, i.service, i.severity, i.started_at
        FROM incidents i
        WHERE i.status = 'open'
        ORDER BY i.started_at DESC
    """,
}


# ---------------------------------------------------------------------------
# In-memory SQLite seed
# ---------------------------------------------------------------------------

_CREATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    service TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tier TEXT NOT NULL,
    industry TEXT
);

CREATE TABLE IF NOT EXISTS incident_customers (
    incident_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    PRIMARY KEY (incident_id, customer_id)
);

CREATE TABLE IF NOT EXISTS services (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT,
    owner_team_id TEXT
);

CREATE TABLE IF NOT EXISTS teams (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    slack TEXT
);

CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    decision_type TEXT,
    service TEXT,
    created_at TEXT,
    summary TEXT
);
"""

_INCIDENT_ROWS = [
    ("inc-001", "Payments API latency spike (Q4 2023)",          "Payments API",       "P1", "resolved", "2023-10-15T09:00:00", "2023-10-15T12:30:00"),
    ("inc-002", "Identity Service auth failures (Q4 2023)",      "Identity Service",   "P2", "resolved", "2023-11-02T14:00:00", "2023-11-02T16:45:00"),
    ("inc-003", "Data Pipeline backfill timeout (Q4 2023)",      "Data Pipeline",      "P2", "resolved", "2023-12-10T03:00:00", "2023-12-10T09:00:00"),
    ("inc-004", "Payments API outage (Q1 2024)",                  "Payments API",       "P1", "resolved", "2024-01-22T11:00:00", "2024-01-22T14:00:00"),
    ("inc-005", "Notification Service queue saturation (Q1 2024)","Notification Service","P2", "resolved", "2024-02-14T08:00:00", "2024-02-14T10:30:00"),
    ("inc-006", "Billing Engine invoice generation error (Q1 2024)","Billing Engine",   "P3", "resolved", "2024-03-05T15:00:00", "2024-03-05T16:00:00"),
    ("inc-007", "Analytics Dashboard cold-start failure (Q2 2024)","Analytics Dashboard","P3","resolved", "2024-04-18T07:00:00", "2024-04-18T08:00:00"),
    ("inc-008", "Payments API rate-limiter misconfiguration (Q2 2024)","Payments API",  "P2", "resolved", "2024-05-30T13:00:00", "2024-05-30T14:30:00"),
    ("inc-009", "Search Service index rebuild crash (Q2 2024)",   "Search Service",     "P2", "resolved", "2024-06-12T23:00:00", "2024-06-13T02:00:00"),
    ("inc-010", "Identity Service token expiry bug (Q3 2024)",   "Identity Service",   "P1", "resolved", "2024-07-08T10:00:00", "2024-07-08T11:00:00"),
    ("inc-011", "Customer Portal 502 storm (Q3 2024)",           "Customer Portal",    "P2", "resolved", "2024-08-20T16:00:00", "2024-08-20T17:30:00"),
    ("inc-012", "Data Pipeline schema migration failure (Q3 2024)","Data Pipeline",     "P2", "open",     "2024-09-25T22:00:00", None),
]

_CUSTOMER_ROWS = [
    ("cust-001", "Acme Corp",          "enterprise",  "Financial Services"),
    ("cust-002", "TechNova Solutions", "enterprise",  "Technology"),
    ("cust-003", "GlobalRetail Group", "enterprise",  "Retail"),
    ("cust-004", "MidCo Industries",   "mid-market",  "Manufacturing"),
    ("cust-005", "DataSight Inc",      "mid-market",  "Analytics"),
    ("cust-006", "CloudBridge LLC",    "mid-market",  "Cloud Services"),
    ("cust-007", "QuickTrade",         "mid-market",  "E-commerce"),
    ("cust-008", "StartSpark",         "smb",         "Technology"),
    ("cust-009", "LocalFirst Bank",    "smb",         "Financial Services"),
    ("cust-010", "GreenLeaf Media",    "smb",         "Media"),
]

_INCIDENT_CUSTOMER_ROWS = [
    ("inc-001", "cust-001"), ("inc-001", "cust-003"), ("inc-001", "cust-007"),
    ("inc-002", "cust-002"), ("inc-002", "cust-005"),
    ("inc-003", "cust-004"),
    ("inc-004", "cust-001"), ("inc-004", "cust-002"), ("inc-004", "cust-003"), ("inc-004", "cust-007"),
    ("inc-005", "cust-006"), ("inc-005", "cust-008"),
    ("inc-006", "cust-004"), ("inc-006", "cust-009"),
    ("inc-008", "cust-001"), ("inc-008", "cust-002"),
    ("inc-009", "cust-005"), ("inc-009", "cust-010"),
    ("inc-010", "cust-001"), ("inc-010", "cust-002"), ("inc-010", "cust-003"),
    ("inc-011", "cust-006"), ("inc-011", "cust-007"), ("inc-011", "cust-008"),
    ("inc-012", "cust-004"), ("inc-012", "cust-005"),
]


def _create_in_memory_db() -> sqlite3.Connection:
    """Create and seed an in-memory SQLite database with the sample data."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(_CREATE_SCHEMA)
    conn.executemany(
        "INSERT OR IGNORE INTO incidents VALUES (?,?,?,?,?,?,?)",
        _INCIDENT_ROWS,
    )
    conn.executemany(
        "INSERT OR IGNORE INTO customers VALUES (?,?,?,?)",
        _CUSTOMER_ROWS,
    )
    conn.executemany(
        "INSERT OR IGNORE INTO incident_customers VALUES (?,?)",
        _INCIDENT_CUSTOMER_ROWS,
    )
    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# SQL Retriever
# ---------------------------------------------------------------------------

class SQLRetriever:
    """
    Retrieves structured data by executing SQL templates against SQLite.

    All queries are validated with validate_sql() before execution.
    Returns Evidence objects with source_type='sql'.
    """

    def __init__(self, connection: sqlite3.Connection | None = None) -> None:
        self._conn = connection or _create_in_memory_db()

    @contextmanager
    def _cursor(self) -> Generator[sqlite3.Cursor, None, None]:
        cur = self._conn.cursor()
        try:
            yield cur
        finally:
            cur.close()

    def _execute_template(
        self,
        template_name: str,
        params: dict,
    ) -> tuple[list[dict], str]:
        """
        Execute a named SQL template with the given parameters.
        Returns (rows_as_dicts, rendered_sql).
        """
        sql = _TEMPLATES[template_name].strip()
        validate_sql(sql)
        with self._cursor() as cur:
            cur.execute(sql, params)
            rows = [dict(r) for r in cur.fetchall()]
        return rows, sql

    # ------------------------------------------------------------------
    # Public query methods
    # ------------------------------------------------------------------

    def get_incidents_by_service(self, service_name: str) -> list[Evidence]:
        """Return all incidents for a given service."""
        rows, sql = self._execute_template(
            "incidents_by_service",
            {"service": service_name},
        )
        evidence = []
        for row in rows:
            content = (
                f"Incident '{row['title']}' on {row['service']}. "
                f"Severity: {row['severity']}, Status: {row['status']}. "
                f"Started: {row['started_at']}. "
                f"Resolved: {row['resolved_at'] or 'ongoing'}."
            )
            evidence.append(Evidence(
                id=f"ev-sql-{uuid.uuid4().hex[:8]}",
                source_type=SourceTypeEnum.sql,
                locator=sql,
                content=content,
                score=1.0,
                metadata={
                    "incident_id": row["id"],
                    "service": row["service"],
                    "severity": row["severity"],
                    "status": row["status"],
                    "query_template": "incidents_by_service",
                },
            ))
        logger.debug("get_incidents_by_service(%s): %d rows", service_name, len(evidence))
        return evidence

    def get_incidents_last_quarter(
        self,
        service_name: str,
        quarter_start: str,
        quarter_end: str,
    ) -> list[Evidence]:
        """Return incidents for a service within a time range."""
        rows, sql = self._execute_template(
            "incidents_last_quarter",
            {"service": service_name, "quarter_start": quarter_start, "quarter_end": quarter_end},
        )
        evidence = []
        for row in rows:
            content = (
                f"Incident '{row['title']}' on {row['service']} "
                f"(severity: {row['severity']}, status: {row['status']}). "
                f"Started: {row['started_at']}. "
                f"Resolved: {row['resolved_at'] or 'ongoing'}."
            )
            evidence.append(Evidence(
                id=f"ev-sql-{uuid.uuid4().hex[:8]}",
                source_type=SourceTypeEnum.sql,
                locator=sql,
                content=content,
                score=1.0,
                metadata={
                    "incident_id": row["id"],
                    "service": row["service"],
                    "severity": row["severity"],
                    "status": row["status"],
                    "query_template": "incidents_last_quarter",
                },
            ))
        logger.debug(
            "get_incidents_last_quarter(%s, %s-%s): %d rows",
            service_name, quarter_start, quarter_end, len(evidence),
        )
        return evidence

    def get_customers_by_incident(self, incident_id: str) -> list[Evidence]:
        """Return customers impacted by a specific incident."""
        rows, sql = self._execute_template(
            "customers_by_incident",
            {"incident_id": incident_id},
        )
        evidence = []
        for row in rows:
            content = (
                f"Customer '{row['name']}' (tier: {row['tier']}) "
                f"was impacted by incident {incident_id}."
            )
            evidence.append(Evidence(
                id=f"ev-sql-{uuid.uuid4().hex[:8]}",
                source_type=SourceTypeEnum.sql,
                locator=sql,
                content=content,
                score=1.0,
                metadata={
                    "customer_id": row["id"],
                    "customer_name": row["name"],
                    "incident_id": incident_id,
                    "query_template": "customers_by_incident",
                },
            ))
        return evidence

    def retrieve(self, query: str) -> list[Evidence]:
        """
        High-level retrieval used by SQLAgent (Phase 9).

        Routes the natural-language query to appropriate templates by scanning
        for service names and time-range keywords.
        """
        evidence: list[Evidence] = []
        q_lower = query.lower()

        service_names = [
            "Payments API", "Identity Service", "Data Pipeline",
            "Analytics Dashboard", "Notification Service", "Billing Engine",
            "Customer Portal", "Search Service",
        ]
        matched_service: str | None = None
        for svc in service_names:
            if svc.lower() in q_lower:
                matched_service = svc
                break

        if matched_service:
            if "last quarter" in q_lower:
                evidence.extend(
                    self.get_incidents_last_quarter(
                        matched_service, "2024-07-01", "2024-10-01",
                    )
                )
            else:
                evidence.extend(self.get_incidents_by_service(matched_service))
        else:
            evidence.extend(self.get_open_incidents())

        return evidence

    def execute_raw(self, sql: str) -> list[Evidence]:
        """
        Execute a pre-validated SQL string and return Evidence objects.

        validate_sql() MUST be called by the caller before this method.
        The SQLAgent always validates first (Phase 9 P9-2).
        """
        validate_sql(sql)
        with self._cursor() as cur:
            cur.execute(sql)
            rows = [dict(r) for r in cur.fetchall()]
        evidence: list[Evidence] = []
        for row in rows:
            content = ", ".join(f"{k}: {v}" for k, v in row.items())
            evidence.append(Evidence(
                id=f"ev-sql-raw-{uuid.uuid4().hex[:8]}",
                source_type=SourceTypeEnum.sql,
                locator=sql,
                content=content,
                score=1.0,
                metadata={"raw_sql": True},
            ))
        return evidence

    def get_open_incidents(self) -> list[Evidence]:
        """Return all currently open incidents."""
        rows, sql = self._execute_template("open_incidents", {})
        evidence = []
        for row in rows:
            content = (
                f"Open incident: '{row['title']}' on {row['service']} "
                f"(severity: {row['severity']}). "
                f"Started: {row['started_at']}."
            )
            evidence.append(Evidence(
                id=f"ev-sql-{uuid.uuid4().hex[:8]}",
                source_type=SourceTypeEnum.sql,
                locator=sql,
                content=content,
                score=1.0,
                metadata={
                    "incident_id": row["id"],
                    "severity": row["severity"],
                    "query_template": "open_incidents",
                },
            ))
        return evidence


# ---------------------------------------------------------------------------
# Singleton getter
# ---------------------------------------------------------------------------

_sql_instance: SQLRetriever | None = None


def get_sql_retriever() -> SQLRetriever:
    global _sql_instance
    if _sql_instance is None:
        _sql_instance = SQLRetriever()
    return _sql_instance


def reset_sql_retriever() -> None:
    global _sql_instance
    _sql_instance = None
