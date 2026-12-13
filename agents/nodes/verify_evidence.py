"""Node 9: evidence verification - produce a draft answer and check every claim against evidence."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import record_llm, tracer_for
from agents.specialists import AnswerSynthesisAgent, EvidenceVerificationAgent

NODE = "verify_evidence"


async def verify_evidence(state: dict[str, Any]) -> dict[str, Any]:
    """Build a draft from the evidence and verify it. The verified draft feeds `synthesize_answer`."""
    tracer = tracer_for(state)
    usage_total: dict[str, Any] = {}
    async with tracer.node(NODE):
        draft, usage, ms = await AnswerSynthesisAgent().synthesize(
            state["question"],
            state.get("subquestions") or [],
            state.get("evidence") or [],
            state.get("missing_evidence") or [],
        )
        await record_llm(tracer, NODE, usage, ms, "draft answer")
        verification, v_usage, v_ms = await EvidenceVerificationAgent().verify(
            draft, state.get("evidence") or []
        )
        await record_llm(tracer, NODE, v_usage, v_ms, "claim verification")
        usage_total = (
            {
                k: (usage.get(k, 0) or 0) + (v_usage.get(k, 0) or 0)
                for k in ("prompt_tokens", "completion_tokens", "total_tokens", "estimated_cost_usd")
            }
            if (usage or v_usage)
            else {}
        )
        await tracer.record(
            "node_completed",
            f"{sum(1 for c in verification['claims'] if c['supported'])}/{len(verification['claims'])} claims supported",
            node=NODE,
            payload={"supported_ratio": verification["supported_ratio"]},
        )
    return {
        "answer": draft,
        "verification": verification,
        "token_usage": usage_total,
        "completed_nodes": [NODE],
        "current_node": NODE,
    }
