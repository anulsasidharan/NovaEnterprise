"""
SQL specialist agent — Phase 9 (P9-2).

SQLAgent executes validated SQL against the SQLite instance using the
SQLRetriever from Phase 6.  It is a thin wrapper:

  1. Accepts a sub-question (plain text)
  2. Calls SQLRetriever.retrieve(query) which uses safe SQL templates
  3. Optionally asks the LLM to generate *additional* SQL, then validates
     it through validate_sql() before executing (CLAUDE.md invariant 2)
  4. Returns Evidence objects with source_type="sql"

The agent never executes any SQL that has not passed validate_sql().
LLM-generated SQL is an *addition* to, not a replacement for, the
template-based retrieval.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from backend.app.core.guardrails import validate_sql
from backend.app.core.llm import get_llm
from backend.app.schemas.common import Evidence
from rag.sql_retrieval import SQLRetriever

logger = logging.getLogger(__name__)

# Prompt template for LLM-assisted SQL generation (read-only only)
_SQL_GEN_PROMPT = """You are a read-only SQL assistant for the NovaEnterprise database.
Allowed tables: incidents, services, customers, incident_customers, decisions, teams.
Write a single SELECT query (no semicolons, no DML) to answer the question below.
Return ONLY the raw SQL query, nothing else.

Question: {question}
SQL:"""


class SQLAgent:
    """
    Specialist agent for SQL retrieval.

    Parameters
    ----------
    use_llm_sql : bool
        When True, the agent asks the LLM to generate additional SQL after
        running the template-based queries.  The generated SQL is always
        validated before execution.  Default: False (safe, offline).
    """

    def __init__(self, use_llm_sql: bool = False) -> None:
        self._retriever = SQLRetriever()
        self._use_llm_sql = use_llm_sql

    def run(self, sub_question: str) -> list[dict[str, Any]]:
        """
        Execute SQL retrieval for a sub-question.

        Returns a list of Evidence dicts (serialised).
        """
        evidence: list[Evidence] = []

        # Template-based retrieval (always safe)
        try:
            template_evidence = self._retriever.retrieve(sub_question)
            evidence.extend(template_evidence)
            logger.debug(
                "SQLAgent template retrieval: %d items for '%s'",
                len(template_evidence),
                sub_question[:60],
            )
        except Exception:
            logger.exception("SQLAgent template retrieval failed")

        # Optional LLM-generated SQL (must pass validate_sql)
        if self._use_llm_sql:
            try:
                llm = get_llm()
                prompt = _SQL_GEN_PROMPT.format(question=sub_question)
                result = llm.invoke(prompt)
                raw_sql = (result.content if hasattr(result, "content") else str(result)).strip()

                # Strip markdown code fences if present
                if raw_sql.startswith("```"):
                    raw_sql = "\n".join(
                        line for line in raw_sql.splitlines()
                        if not line.strip().startswith("```")
                    ).strip()

                validate_sql(raw_sql)
                llm_evidence = self._retriever.execute_raw(raw_sql)
                evidence.extend(llm_evidence)
                logger.debug(
                    "SQLAgent LLM SQL: %d additional items", len(llm_evidence)
                )
            except ValueError as exc:
                logger.warning("SQLAgent LLM SQL blocked by validator: %s", exc)
            except Exception:
                logger.exception("SQLAgent LLM SQL failed")

        return [e.model_dump() for e in evidence]


def run_sql_agent(sub_question: str) -> list[dict[str, Any]]:
    """Convenience function used by workflow nodes."""
    return SQLAgent().run(sub_question)
