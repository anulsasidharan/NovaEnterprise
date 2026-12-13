"""Node 3: decompose the question into sub-questions (simple questions get one)."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import record_llm, tracer_for
from agents.rules import strategy_for
from agents.specialists import ResearchAgent
from app.core.config import settings

NODE = "decompose"


async def decompose(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    analysis = state.get("analysis") or {}
    options = state.get("options") or {}
    max_sq = int(options.get("max_subquestions") or settings.max_subquestions)
    async with tracer.node(NODE):
        if state.get("complexity") == "simple":
            subquestions = [
                {
                    "id": "sq1",
                    "text": state["question"].strip(),
                    "strategy": strategy_for(state["question"], analysis),
                    "status": "pending",
                    "depends_on": [],
                }
            ]
            usage: dict[str, Any] = {}
        else:
            subquestions, usage, ms = await ResearchAgent().decompose(state["question"], analysis, max_sq)
            await record_llm(tracer, NODE, usage, ms, "decomposition")
        await tracer.record(
            "node_completed",
            f"{len(subquestions)} sub-question(s): "
            + "; ".join(f"{sq['id']}[{sq['strategy']}]" for sq in subquestions),
            node=NODE,
            payload={"subquestions": subquestions},
        )
    return {
        "subquestions": subquestions,
        "token_usage": usage,
        "completed_nodes": [NODE],
        "current_node": NODE,
    }
