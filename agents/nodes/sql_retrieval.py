"""Node 5b: SQL retrieval for record-oriented sub-questions (validated, read-only)."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import record_llm, record_query, subquestions_for, tracer_for
from agents.specialists import SQLAgent

NODE = "sql_retrieval"


async def sql_retrieval(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    agent = SQLAgent()
    analysis = state.get("analysis") or {}
    records: list[dict[str, Any]] = list(state.get("sql_queries") or [])
    evidence: list[dict[str, Any]] = list(state.get("sql_evidence") or [])
    usage_total: dict[str, Any] = {}
    async with tracer.node(NODE):
        for sq in subquestions_for(state, ("sql",)):
            result, usage, ms = await agent.run(sq, analysis, state.get("time_range"))
            if usage:
                await record_llm(tracer, NODE, usage, ms, "sql generation")
                usage_total = usage
            records.append(
                {
                    "subquestion_id": sq["id"],
                    "sql": result.sql,
                    "tables": result.tables,
                    "row_count": result.row_count,
                    "rows_preview": result.rows[:10],
                    "duration_ms": result.duration_ms,
                    "error": result.error,
                }
            )
            evidence.extend(agent.to_evidence(sq["id"], result))
            await tracer.tool_call(
                "run_sql_readonly",
                {"subquestion": sq["id"], "template": result.template},
                result.error or f"{result.row_count} rows",
                result.duration_ms,
                node=NODE,
            )
            await record_query(
                state,
                subquestion_id=sq["id"],
                strategy="sql",
                query_text=result.sql,
                result_count=result.row_count,
                duration_ms=result.duration_ms,
                error=result.error,
            )
    queue = [n for n in state.get("retrieval_queue") or [] if n != NODE]
    return {
        "sql_queries": records,
        "sql_evidence": evidence,
        "retrieval_queue": queue,
        "strategies_used": sorted(set(state.get("strategies_used") or []) | {"sql"}),
        "token_usage": usage_total,
        "completed_nodes": [NODE],
        "current_node": NODE,
    }
