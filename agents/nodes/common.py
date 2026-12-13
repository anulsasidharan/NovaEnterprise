"""Helpers shared by graph nodes."""

from __future__ import annotations

from typing import Any

from app.core.database import session_scope
from app.core.observability import WorkflowTracer
from app.repositories import domain as domain_repo
from app.repositories import research as repo


def tracer_for(state: dict[str, Any]) -> WorkflowTracer:
    return WorkflowTracer(state["session_id"], state["session_id"])


async def record_llm(
    tracer: WorkflowTracer, node: str, usage: dict[str, Any], duration_ms: int, purpose: str
) -> None:
    if usage:
        await tracer.llm_call(node, usage, duration_ms, purpose)


async def record_query(
    state: dict[str, Any],
    *,
    subquestion_id: str | None,
    strategy: str,
    query_text: str,
    result_count: int,
    duration_ms: int,
    error: str | None = None,
) -> None:
    async with session_scope() as db:
        await repo.record_query(
            db,
            session_id=state["session_id"],
            subquestion_id=subquestion_id,
            strategy=strategy,
            query_text=query_text,
            result_count=result_count,
            duration_ms=duration_ms,
            error=error,
        )


async def entity_dictionary() -> dict[str, list[tuple[str, str]]]:
    async with session_scope() as db:
        return await domain_repo.entity_dictionary(db)


def subquestions_for(state: dict[str, Any], strategies: tuple[str, ...]) -> list[dict[str, Any]]:
    plan = state.get("retrieval_plan") or {}
    wanted = {s["subquestion_id"] for s in plan.get("steps", []) if s["strategy"] in strategies}
    return [sq for sq in state.get("subquestions") or [] if sq["id"] in wanted]


def mark_done(
    subquestions: list[dict[str, Any]], ids: set[str], status: str = "done"
) -> list[dict[str, Any]]:
    return [{**sq, "status": status} if sq["id"] in ids else sq for sq in subquestions]
