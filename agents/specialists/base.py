"""Shared helper for specialist agents: one structured LLM call with telemetry."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from app.core.llm import estimate_cost_usd, get_llm, usage_from_message


async def call_structured[T: BaseModel](
    schema: type[T], system_prompt: str, user_prompt: str
) -> tuple[T, dict[str, Any], int]:
    """Run `llm.with_structured_output(schema)` and return (result, usage, duration_ms).

    TEACHING POINT: structured output turns the model into a typed function.
    The Pydantic schema *is* the contract between the LLM and the rest of the app.
    """
    llm = get_llm()
    messages = [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
    start = time.perf_counter()
    result: Any
    try:
        runnable = llm.with_structured_output(schema, include_raw=True)
        result = await runnable.ainvoke(messages)
    except TypeError:  # provider does not accept include_raw
        result = await llm.with_structured_output(schema).ainvoke(messages)
    duration_ms = int((time.perf_counter() - start) * 1000)

    if isinstance(result, dict) and "parsed" in result:
        parsed = result["parsed"]
        usage = usage_from_message(result["raw"]) if result.get("raw") is not None else {}
        if parsed is None:
            raise ValueError(f"LLM returned unparseable structured output: {result.get('parsing_error')}")
    else:
        parsed = result
        text_len = len(system_prompt) + len(user_prompt)
        prompt_tokens, completion_tokens = max(1, text_len // 4), 120
        model = getattr(llm, "model_name", "fake-chat")
        usage = {
            "model": model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "estimated_cost_usd": estimate_cost_usd(model, prompt_tokens, completion_tokens),
        }
    return parsed, usage, duration_ms


async def call_text(system_prompt: str, user_prompt: str) -> tuple[str, dict[str, Any], int]:
    llm = get_llm()
    start = time.perf_counter()
    msg = await llm.ainvoke([SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)])
    duration_ms = int((time.perf_counter() - start) * 1000)
    return str(msg.content), usage_from_message(msg), duration_ms


async def with_retry(coro_factory, attempts: int = 2, delay: float = 0.2):
    """Small retry helper for flaky LLM/tool calls."""
    last: Exception | None = None
    for i in range(attempts):
        try:
            return await coro_factory()
        except Exception as exc:  # noqa: BLE001
            last = exc
            if i < attempts - 1:
                await asyncio.sleep(delay)
    assert last is not None
    raise last
