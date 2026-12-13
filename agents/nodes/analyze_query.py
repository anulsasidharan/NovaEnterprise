"""Node 1: analyse the question (intent, entities, time range) and load the four memory scopes."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import entity_dictionary, record_llm, tracer_for
from agents.specialists import ResearchSupervisorAgent
from memory.memory_service import memory_service

NODE = "analyze_query"


async def analyze_query(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    async with tracer.node(NODE):
        dictionary = await entity_dictionary()
        analysis, extra, usage, ms = await ResearchSupervisorAgent().analyze(state["question"], dictionary)
        await record_llm(tracer, NODE, usage, ms, "query analysis")
        scan = {k: extra[k] for k in ("suspicious", "findings", "risk_score")}
        if scan["suspicious"]:
            await tracer.record(
                "error",
                f"Prompt-injection patterns in question: {', '.join(scan['findings'])} (treated as data)",
                node=NODE,
                payload=scan,
            )
        memory = await memory_service.load_for_question(
            user_id=state["user_id"],
            conversation_id=state.get("conversation_id"),
            question=state["question"],
            session_id=state["session_id"],
        )
        await memory_service.append_conversation(state.get("conversation_id"), "user", state["question"])
        await tracer.record(
            "retrieval",
            f"Loaded memory: {len(memory['user_memory'])} user, {len(memory['conversation_memory'])} conversation, "
            f"{len(memory['organizational_memory'])} organizational, {len(memory['previous_research'])} previous research",
            node=NODE,
            payload={"entities": analysis["entities"], "time_range": extra["time_range"]},
        )
    return {
        "analysis": analysis,
        "time_range": extra["time_range"],
        "injection_scan": scan,
        "memory_used": memory,
        "token_usage": usage,
        "completed_nodes": [NODE],
        "current_node": NODE,
    }
