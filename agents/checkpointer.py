"""LangGraph checkpointer factory.

TEACHING POINT: a checkpointer saves the graph state after every node. That is
what makes `interrupt()` durable: the process can restart and the approval can
still resume. `:memory:` is fine for tests; a file (or Postgres) for real runs.

PRODUCTION EXTENSION: use `langgraph-checkpoint-postgres` pointed at Supabase.
"""

from __future__ import annotations

import os

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver

from app.core.config import settings

_saver: BaseCheckpointSaver | None = None


async def get_checkpointer() -> BaseCheckpointSaver:
    global _saver
    if _saver is not None:
        return _saver
    path = settings.checkpoint_db_path
    if path == ":memory:":
        _saver = InMemorySaver()
        return _saver
    import aiosqlite
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    conn = await aiosqlite.connect(path)
    saver = AsyncSqliteSaver(conn)
    await saver.setup()
    _saver = saver
    return _saver


async def close_checkpointer() -> None:
    """Close the SQLite connection so scripts exit cleanly (aiosqlite keeps a worker thread alive)."""
    global _saver
    conn = getattr(_saver, "conn", None)
    if conn is not None:
        try:
            await conn.close()
        except Exception:  # pragma: no cover
            pass
    _saver = None


def reset_checkpointer() -> None:
    global _saver
    _saver = None
