"""Workflow tracing: node timings, tool calls, LLM usage, errors.

TEACHING POINT: we expose *inspectable* workflow information (which node ran,
how long it took, which tool was called, how many tokens were used). We never
store or expose hidden chain-of-thought.

LangSmith: set LANGCHAIN_TRACING_V2=true + LANGCHAIN_API_KEY and every LLM call
is traced automatically by LangChain - no code change required.
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Any

from app.core.config import settings
from app.core.database import session_scope
from app.core.logging import log_event, workflow_id_ctx
from app.models import WorkflowEvent

logger = logging.getLogger("workflow")


# Env vars that name a tracing project. The SDK refuses to trace (logs and drops the run) when
# the environment names both a project and an agent address, so address mode must clear these.
_PROJECT_ENV_VARS = ("LANGSMITH_PROJECT", "LANGCHAIN_PROJECT", "LANGSMITH_SESSION", "LANGCHAIN_SESSION")


def tracing_destination() -> str:
    """Human-readable destination for logs: `agent nova/local` or `project <name>`."""
    if settings.uses_agent_address:
        return f"agent {settings.langsmith_agent_id}/{settings.langsmith_agent_environment.lower()}"
    return f"project {settings.tracing_project}"


def configure_langsmith() -> bool:
    """Push LangSmith settings into the environment the langsmith SDK and LangChain read.

    pydantic-settings reads `.env` into `settings` but not into `os.environ`, and the SDK only
    looks at `os.environ`, so this must run before the first traced call (the app lifespan).
    Traces go to the agent address (LANGSMITH_AGENT_ID + LANGSMITH_AGENT_ENVIRONMENT) when both
    are set, otherwise to the project.
    """
    if not settings.tracing_enabled:
        return False

    if settings.uses_agent_address:
        from langsmith import agent_address

        try:  # validate now so a bad id fails loudly at startup, not silently per run
            agent_address(settings.langsmith_agent_id, settings.langsmith_agent_environment)
        except Exception as exc:  # noqa: BLE001
            logger.error("LangSmith tracing disabled: invalid agent address: %s", exc)
            return False

    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.tracing_api_key
    os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint
    # Drop the legacy names so a stale value in the shell can't disagree with the ones above.
    # (TRACING_V2 is checked before TRACING, so a leftover "false" there would switch tracing off.)
    for legacy in ("LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING_V2", "LANGCHAIN_API_KEY", "LANGCHAIN_ENDPOINT"):
        os.environ.pop(legacy, None)

    if settings.uses_agent_address:
        os.environ["LANGSMITH_AGENT_ID"] = settings.langsmith_agent_id
        os.environ["LANGSMITH_AGENT_ENVIRONMENT"] = settings.langsmith_agent_environment
        for name in _PROJECT_ENV_VARS:
            os.environ.pop(name, None)
    else:
        os.environ.pop("LANGSMITH_AGENT_ID", None)
        os.environ.pop("LANGSMITH_AGENT_ENVIRONMENT", None)
        os.environ["LANGSMITH_PROJECT"] = settings.tracing_project

    _clear_langsmith_env_cache()
    return True


def _clear_langsmith_env_cache() -> None:
    """The SDK memoises env lookups; forget anything read before we set the variables."""
    from langsmith import utils as ls_utils

    for fn in (ls_utils.get_env_var, ls_utils.get_tracer_project):
        cache_clear = getattr(fn, "cache_clear", None)
        if cache_clear:
            cache_clear()


class WorkflowTracer:
    """Records workflow events for one run. Cheap to construct; one DB write per event."""

    def __init__(self, workflow_id: str, session_id: str | None = None) -> None:
        self.workflow_id = workflow_id
        self.session_id = session_id
        workflow_id_ctx.set(workflow_id)

    async def record(
        self,
        event_type: str,
        message: str = "",
        *,
        node: str | None = None,
        tool: str | None = None,
        duration_ms: int | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        log_event(
            logger,
            event_type,
            node=node,
            tool=tool,
            duration_ms=duration_ms,
            detail=message,
            **(payload or {}),
        )
        try:
            async with session_scope() as db:
                db.add(
                    WorkflowEvent(
                        workflow_id=self.workflow_id,
                        session_id=self.session_id,
                        event_type=event_type,
                        node=node,
                        tool=tool,
                        message=message[:2000],
                        duration_ms=duration_ms,
                        payload=_safe_payload(payload or {}),
                    )
                )
        except Exception:  # never let telemetry break the workflow
            logger.exception("failed to persist workflow event")

    @asynccontextmanager
    async def node(self, name: str):
        """`async with tracer.node("analyze_query"): ...` records start/finish/duration."""
        start = time.perf_counter()
        await self.record("node_started", f"{name} started", node=name)
        try:
            yield
        except Exception as exc:
            ms = int((time.perf_counter() - start) * 1000)
            await self.record("error", f"{name} failed: {exc}", node=name, duration_ms=ms)
            raise
        ms = int((time.perf_counter() - start) * 1000)
        await self.record("node_completed", f"{name} completed", node=name, duration_ms=ms)

    async def tool_call(
        self, tool: str, arguments: dict, result_summary: str, duration_ms: int, node: str | None = None
    ):
        await self.record(
            "tool_called",
            f"{tool}: {result_summary}"[:500],
            node=node,
            tool=tool,
            duration_ms=duration_ms,
            payload={"arguments": arguments},
        )

    async def llm_call(self, node: str, usage: dict[str, Any], duration_ms: int, purpose: str = ""):
        await self.record(
            "llm_called",
            f"LLM call ({purpose or node}) - {usage.get('total_tokens', 0)} tokens",
            node=node,
            duration_ms=duration_ms,
            payload=usage,
        )


def _safe_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Keep payloads JSON-serialisable and small."""
    import json

    try:
        text = json.dumps(payload, default=str)
    except Exception:
        return {"repr": repr(payload)[:1000]}
    if len(text) > 20000:
        return {"truncated": True, "preview": text[:2000]}
    return json.loads(text)


class UsageAccumulator:
    """Sums token usage across all LLM calls in a workflow (for the WorkflowState)."""

    def __init__(self) -> None:
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.estimated_cost_usd = 0.0

    def add(self, usage: dict[str, Any]) -> None:
        self.prompt_tokens += int(usage.get("prompt_tokens", 0))
        self.completion_tokens += int(usage.get("completion_tokens", 0))
        self.estimated_cost_usd += float(usage.get("estimated_cost_usd", 0.0))

    def as_dict(self) -> dict[str, Any]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.prompt_tokens + self.completion_tokens,
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
        }


def merge_usage(a: dict[str, Any] | None, b: dict[str, Any] | None) -> dict[str, Any]:
    acc = UsageAccumulator()
    acc.add(a or {})
    acc.add(b or {})
    return acc.as_dict()
