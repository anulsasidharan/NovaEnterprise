"""Runs the research LangGraph for a question and keeps the DB copy of the state fresh.

Flow:
  POST /research           -> create_session() then start_research() in a background task
      graph.astream(...)   -> after every node we persist the ResearchSession JSON (UI polls it)
  GET /research/{id}       -> reads the persisted projection
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from agents.graph import get_graph
from agents.state import initial_state, to_session_dict
from app.core.database import session_scope
from app.core.logging import workflow_id_ctx
from app.core.observability import WorkflowTracer
from app.repositories import research as repo

logger = logging.getLogger(__name__)


async def create_session(
    question: str, user_id: str, conversation_id: str | None, options: dict | None
) -> dict[str, Any]:
    state = initial_state(str(uuid.uuid4()), user_id, question, conversation_id, options)
    async with session_scope() as db:
        await repo.create_session(
            db,
            session_id=state["session_id"],
            user_id=user_id,
            question=question,
            conversation_id=conversation_id,
            state=to_session_dict(state),
        )
    return state


async def _persist(state: dict[str, Any]) -> None:
    async with session_scope() as db:
        await repo.save_session_state(db, state["session_id"], to_session_dict(state))


async def start_research(state: dict[str, Any]) -> dict[str, Any]:
    """Run the graph to completion. Safe to call in a background task."""
    session_id = state["session_id"]
    workflow_id_ctx.set(session_id)
    graph = await get_graph()
    # run_name / tags / metadata label the LangSmith trace (no-ops when tracing is off).
    # `conversation_id` groups follow-up questions; `session_id` matches the API's research id.
    config = {
        "configurable": {"thread_id": session_id},
        "run_name": "nova_research",
        "tags": ["research"],
        "metadata": {
            "session_id": session_id,
            "conversation_id": state.get("conversation_id") or session_id,
            "user_id": state.get("user_id"),
        },
    }
    last: dict[str, Any] = dict(state)
    try:
        async for values in graph.astream(state, config=config, stream_mode="values"):
            last = values
            await _persist(last)
        return last
    except Exception as exc:  # noqa: BLE001
        logger.exception("research session %s failed", session_id)
        last = dict(last)
        last["status"] = "failed"
        last["errors"] = list(last.get("errors") or []) + [f"{type(exc).__name__}: {exc}"[:500]]
        last["finished_at"] = datetime.now(UTC).isoformat()
        await _persist(last)
        await WorkflowTracer(session_id, session_id).record(
            "error", f"workflow failed: {exc}"[:500], node=last.get("current_node")
        )
        return last


async def run_question(
    question: str, user_id: str, conversation_id: str | None = None, options: dict | None = None
) -> dict[str, Any]:
    """Convenience for scripts/tests: create + run synchronously, return the API projection."""
    state = await create_session(question, user_id, conversation_id, options)
    final = await start_research(state)
    return to_session_dict(final)


async def get_session_dict(session_id: str) -> dict[str, Any] | None:
    async with session_scope() as db:
        row = await repo.get_session(db, session_id)
        return dict(row.state) if row else None
