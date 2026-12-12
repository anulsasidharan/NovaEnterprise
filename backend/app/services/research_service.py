"""
Research service — Phase 11 (P11-4).

Owns the lifecycle of research sessions:

  create_session(question, user_id)
      Allocates a session_id, writes a pending row, returns the id.

  run_workflow(session_id, question)
      Builds the LangGraph graph, invokes it synchronously, then persists
      the final state.  Called via FastAPI BackgroundTasks so the 202 is
      already on the wire before this starts.

  _persist(session_id, update)
      Merges a partial dict into the stored ResearchSessionOut.

  get_session / list_sessions / get_events
      Read-only accessors used by the polling endpoints.

Offline / test mode: all state is kept in dicts (_sessions, _events).
Production path (Phase 11 non-goal): replace dicts with SQLAlchemy rows
and use langgraph-checkpoint-postgres.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from backend.app.schemas.research import ResearchSessionOut, WorkflowEventOut

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


class ResearchService:
    """In-process research session manager (offline / test mode)."""

    def __init__(self) -> None:
        self._sessions: dict[str, ResearchSessionOut] = {}
        self._events: dict[str, list[WorkflowEventOut]] = {}

    # ------------------------------------------------------------------
    # Write path
    # ------------------------------------------------------------------

    def create_session(self, question: str, user_id: str = "anonymous") -> str:
        """Create a new pending session and return its id."""
        session_id = str(uuid.uuid4())
        self._sessions[session_id] = ResearchSessionOut(
            id=session_id,
            question=question,
            status="pending",
            created_at=_now(),
        )
        self._events[session_id] = []
        logger.info("Created research session %s for user=%s", session_id, user_id)
        return session_id

    def _persist(self, session_id: str, update: dict[str, Any]) -> None:
        """Merge *update* into the stored session object."""
        session = self._sessions.get(session_id)
        if session is None:
            logger.warning("_persist: session %s not found", session_id)
            return
        self._sessions[session_id] = session.model_copy(update=update)

    def _persist_events(self, session_id: str, raw_events: list[Any]) -> None:
        """Convert WorkflowEvent objects from the tracer into WorkflowEventOut rows."""
        evt_list = self._events.setdefault(session_id, [])
        for ev in raw_events:
            evt_list.append(
                WorkflowEventOut(
                    id=ev.id,
                    session_id=ev.session_id,
                    node_name=ev.node_name,
                    started_at=ev.started_at,
                    completed_at=ev.completed_at,
                    duration_ms=ev.duration_ms,
                    payload=ev.payload or {},
                    error=ev.error,
                )
            )

    def run_workflow(self, session_id: str, question: str) -> None:
        """
        Execute the LangGraph research workflow and persist results.

        Called as a FastAPI BackgroundTask — the 202 response is already sent.

        Status transitions:
          pending → running → completed | failed
        """
        try:
            self._persist(session_id, {"status": "running"})

            from backend.app.core.observability import WorkflowTracer
            from agents.graph import build_graph

            tracer = WorkflowTracer(session_id)
            graph = build_graph(tracer=tracer)

            initial_state: dict[str, Any] = {
                "session_id": session_id,
                "question": question,
                "errors": [],
                "corrective_rounds": 0,
            }
            config = {"configurable": {"thread_id": session_id}}
            final_state: dict[str, Any] = graph.invoke(initial_state, config=config)

            # Persist timing events before updating session status
            self._persist_events(session_id, tracer.flush_events())

            self._persist(
                session_id,
                {
                    "status": "completed",
                    "completed_at": _now(),
                    "answer": final_state.get("answer", ""),
                    "strategies_used": list(final_state.get("strategies_used") or []),
                    "evidence_count": len(final_state.get("evidence") or []),
                    "sub_question_count": len(final_state.get("sub_questions") or []),
                    "corrective_rounds": final_state.get("corrective_rounds", 0),
                    "verification_ratio": final_state.get("verification_ratio"),
                },
            )
            logger.info("Session %s completed", session_id)

        except Exception as exc:
            logger.exception("Session %s workflow failed", session_id)
            self._persist(
                session_id,
                {
                    "status": "failed",
                    "completed_at": _now(),
                    "answer": f"Workflow failed: {exc}",
                },
            )

    # ------------------------------------------------------------------
    # Read path
    # ------------------------------------------------------------------

    def get_session(self, session_id: str) -> ResearchSessionOut | None:
        return self._sessions.get(session_id)

    def list_sessions(
        self, skip: int = 0, limit: int = 20
    ) -> tuple[list[ResearchSessionOut], int]:
        all_sessions = sorted(
            self._sessions.values(), key=lambda s: s.created_at, reverse=True
        )
        return all_sessions[skip : skip + limit], len(all_sessions)

    def get_events(self, session_id: str) -> list[WorkflowEventOut]:
        return self._events.get(session_id, [])


@lru_cache(maxsize=1)
def get_research_service() -> ResearchService:
    """Return the process-level ResearchService singleton."""
    return ResearchService()
