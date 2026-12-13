"""SQL Agent: generates a constrained, read-only SELECT (or picks a template offline) and runs it."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from agents import rules
from agents.prompts import SQL_SYSTEM
from agents.specialists.base import call_structured
from app.core.config import settings
from app.core.guardrails import wrap_untrusted
from rag.sql_retrieval import (
    SCHEMA_DESCRIPTION,
    SqlResult,
    choose_template,
    run_read_only,
    run_template,
    validate_sql,
)


class GeneratedSql(BaseModel):
    sql: str = Field(description="One read-only SELECT statement")
    explanation: str = ""


class SQLAgent:
    name = "sql_agent"
    role = "Structured records"
    description = "Generates validated read-only SQL over the allowlisted enterprise schema (or uses safe templates offline)."
    tools = ["run_sql_readonly"]

    async def run(
        self, subquestion: dict[str, Any], analysis: dict[str, Any], time_range: dict[str, str] | None
    ) -> tuple[SqlResult, dict[str, Any], int]:
        service = rules.primary_service(analysis)
        customer = rules.primary_customer(analysis)
        start = (time_range or {}).get("start")
        end = (time_range or {}).get("end")

        if settings.llm_provider != "fake" and settings.llm_api_key:
            prompt = (
                f"Sub-question: {wrap_untrusted(subquestion['text'], 'user_question')}\n"
                f"Known entities: {analysis.get('entities')}\nTime range: {time_range}\n"
            )
            generated, usage, ms = await call_structured(
                GeneratedSql, SQL_SYSTEM.format(schema=SCHEMA_DESCRIPTION), prompt
            )
            check = validate_sql(generated.sql)
            if check.ok:
                result = await run_read_only(generated.sql)
                if result.error is None:
                    return result, usage, ms
            # PRODUCTION EXTENSION: retry the model with the validation error; here we fall back to a template.
        else:
            usage, ms = {}, 0

        template = choose_template(subquestion["text"])
        result = await run_template(template, service=service, customer=customer, start=start, end=end)
        return result, usage, ms

    @staticmethod
    def to_evidence(subquestion_id: str, result: SqlResult) -> list[dict[str, Any]]:
        if result.error or not result.rows:
            return []
        preview = "; ".join(", ".join(f"{k}={v}" for k, v in row.items()) for row in result.rows[:6])
        return [
            {
                "id": f"sql:{subquestion_id}",
                "source_type": "sql",
                "title": f"SQL result ({result.row_count} rows from {', '.join(result.tables)})",
                "snippet": preview[:600],
                "score": 1.0,
                "metadata": {
                    "locator": f"sql:{','.join(result.tables)}",
                    "template": result.template,
                    "row_count": result.row_count,
                    "subquestion_id": subquestion_id,
                    "rows": result.rows[:20],
                },
            }
        ]
