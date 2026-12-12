"""
Observability tracer — Phase 11 (P11-3).

WorkflowTracer wraps LangGraph nodes to record timing and payloads.
Each node execution becomes a WorkflowEvent that the research service
persists so the frontend can poll GET /api/v1/research/{id}/events.

Design decisions:
  - Events are collected in memory during the workflow run, then flushed
    to the service in one batch after graph.invoke() returns.
  - Errors inside a node are recorded but re-raised so LangGraph can mark
    the graph as failed and so the research service can store status=failed.
  - No external dependencies — this module only uses stdlib.
"""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Generator

logger = logging.getLogger(__name__)


class WorkflowEvent:
    """Timing record for one LangGraph node execution."""

    def __init__(self, session_id: str, node_name: str) -> None:
        self.id = f"evt-{uuid.uuid4().hex[:8]}"
        self.session_id = session_id
        self.node_name = node_name
        self.started_at: datetime = datetime.now(tz=timezone.utc)
        self.completed_at: datetime | None = None
        self.duration_ms: int | None = None
        self.payload: dict[str, Any] = {}
        self.error: str | None = None


class WorkflowTracer:
    """
    Collects per-node execution events for one research session.

    Usage::

        tracer = WorkflowTracer(session_id)
        graph = build_graph(tracer=tracer)
        final_state = graph.invoke(initial_state)
        events = tracer.flush_events()   # list[WorkflowEvent]
    """

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self._events: list[WorkflowEvent] = []

    @contextmanager
    def node(
        self, node_name: str, session_id: str | None = None
    ) -> Generator[WorkflowEvent, None, None]:
        """Context manager — records start/end time for a single node execution."""
        sid = session_id or self.session_id
        event = WorkflowEvent(sid, node_name)
        t0 = time.perf_counter()
        try:
            yield event
            event.completed_at = datetime.now(tz=timezone.utc)
            event.duration_ms = int((time.perf_counter() - t0) * 1000)
        except Exception as exc:
            event.completed_at = datetime.now(tz=timezone.utc)
            event.duration_ms = int((time.perf_counter() - t0) * 1000)
            event.error = str(exc)
            logger.exception("Node %s failed for session %s", node_name, sid)
            raise
        finally:
            self._events.append(event)

    def flush_events(self) -> list[WorkflowEvent]:
        """Return all recorded events and clear the internal buffer."""
        events = list(self._events)
        self._events.clear()
        return events
