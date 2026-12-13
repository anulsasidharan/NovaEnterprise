"""Node 10: final answer synthesis - drop unsupported claims, attach caveats, record memory."""

from __future__ import annotations

import re
from typing import Any

from agents.nodes.common import tracer_for
from memory.memory_service import memory_service

NODE = "synthesize_answer"


async def synthesize_answer(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    answer = dict(state.get("answer") or {"text": "", "citations": [], "confidence": 0.0, "caveats": []})
    verification = state.get("verification") or {"claims": [], "supported_ratio": 0.0}
    async with tracer.node(NODE):
        unsupported = [c["claim"] for c in verification.get("claims", []) if not c["supported"]]
        # TEACHING POINT: unsupported claims are not deleted silently - they become explicit caveats.
        caveats = list(answer.get("caveats") or [])
        for claim in unsupported[:3]:
            caveats.append(f"Could not verify: {claim[:120]}")
        ratio = float(verification.get("supported_ratio") or 0.0)
        answer["caveats"] = caveats
        answer["confidence"] = round(min(float(answer.get("confidence") or 0.5), 0.5 + 0.5 * ratio), 2)
        answer["text"] = re.sub(r"\n{3,}", "\n\n", answer.get("text", "")).strip()
        await memory_service.append_conversation(
            state.get("conversation_id"), "assistant", answer["text"][:1000]
        )
        await memory_service.remember_user_interest(
            state["user_id"],
            state["question"],
            [e["name"] for e in (state.get("analysis") or {}).get("entities") or []],
        )
        await tracer.record(
            "node_completed",
            f"answer ready (confidence {answer['confidence']}, {len(answer.get('citations', []))} citations)",
            node=NODE,
        )
    return {"answer": answer, "completed_nodes": [NODE], "current_node": NODE}
