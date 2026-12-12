"""
In-memory LangGraph checkpointer — Phase 11 (P11-1).

Stores workflow state snapshots keyed by thread_id so the graph can be
replayed or resumed.  For the offline / test mode this is a plain dict;
the production path (Phase 11 non-goal) would swap this for
langgraph-checkpoint-postgres.
"""
from __future__ import annotations

import copy
import logging
from functools import lru_cache
from typing import Any, Iterator

logger = logging.getLogger(__name__)


class InMemoryCheckpointer:
    """Thread-safe in-memory checkpoint store for LangGraph workflows."""

    def __init__(self) -> None:
        self._store: dict[str, list[dict[str, Any]]] = {}

    def _thread_key(self, config: dict[str, Any]) -> str:
        return config.get("configurable", {}).get("thread_id", "default")

    def put(
        self,
        config: dict[str, Any],
        checkpoint: dict[str, Any],
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Store a checkpoint snapshot and return the config unchanged."""
        key = self._thread_key(config)
        entry = {
            "checkpoint": copy.deepcopy(checkpoint),
            "metadata": metadata or {},
            "config": config,
        }
        self._store.setdefault(key, []).append(entry)
        return config

    def get(self, config: dict[str, Any]) -> dict[str, Any] | None:
        """Return the most recent checkpoint for this thread, or None."""
        key = self._thread_key(config)
        entries = self._store.get(key, [])
        return entries[-1] if entries else None

    def list(self, config: dict[str, Any], *, limit: int = 10) -> Iterator[dict[str, Any]]:
        """Yield the most recent *limit* checkpoints, newest first."""
        key = self._thread_key(config)
        entries = self._store.get(key, [])
        for entry in reversed(entries[-limit:]):
            yield entry

    def clear(self, thread_id: str) -> None:
        self._store.pop(thread_id, None)


@lru_cache(maxsize=1)
def get_checkpointer() -> InMemoryCheckpointer:
    """Return the process-level checkpointer singleton."""
    return InMemoryCheckpointer()
