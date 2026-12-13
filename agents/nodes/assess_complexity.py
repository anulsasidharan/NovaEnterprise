"""Node 2: classify complexity (simple / moderate / complex)."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import record_llm, tracer_for
from agents.specialists import ResearchSupervisorAgent

NODE = "assess_complexity"


async def assess_complexity(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    async with tracer.node(NODE):
        level, reason, usage, ms = await ResearchSupervisorAgent().assess_complexity(
            state["question"], state.get("analysis") or {}
        )
        await record_llm(tracer, NODE, usage, ms, "complexity")
        await tracer.record(
            "node_completed", f"complexity={level}: {reason}", node=NODE, payload={"complexity": level}
        )
    return {
        "complexity": level,
        "complexity_reason": reason,
        "token_usage": usage,
        "completed_nodes": [NODE],
        "current_node": NODE,
    }
