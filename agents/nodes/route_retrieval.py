"""Node 4: retrieval router - decide which retrieval nodes must run (vector / SQL / graph / hybrid)."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import record_llm, tracer_for
from agents.rules import retrieval_queue
from agents.specialists import ResearchSupervisorAgent

NODE = "route_retrieval"


async def route_retrieval(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    async with tracer.node(NODE):
        plan, usage, ms = await ResearchSupervisorAgent().plan(
            state["question"], state.get("subquestions") or []
        )
        await record_llm(tracer, NODE, usage, ms, "retrieval plan")
        allowed = (state.get("options") or {}).get("strategies")
        queue = retrieval_queue(plan, allowed)
        await tracer.record(
            "node_completed",
            f"retrieval plan: {' -> '.join(queue) or 'none'}",
            node=NODE,
            payload={"plan": plan, "queue": queue},
        )
    return {
        "retrieval_plan": plan,
        "retrieval_queue": queue,
        "token_usage": usage,
        "completed_nodes": [NODE],
        "current_node": NODE,
    }


def next_retrieval_node(state: dict[str, Any]) -> str:
    """Conditional edge: run the next queued retrieval node, else collect evidence."""
    queue = state.get("retrieval_queue") or []
    return queue[0] if queue else "collect_evidence"
