"""Node 7: which sub-questions still have no evidence? Route to corrective retrieval if allowed."""

from __future__ import annotations

from typing import Any

from agents.nodes.common import tracer_for
from app.core.config import settings

NODE = "check_missing_evidence"


async def check_missing_evidence(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    async with tracer.node(NODE):
        covered = {(e.get("metadata") or {}).get("subquestion_id") for e in state.get("evidence") or []}
        missing = [sq["text"] for sq in state.get("subquestions") or [] if sq["id"] not in covered]
        await tracer.record(
            "node_completed",
            f"{len(missing)} sub-question(s) without evidence",
            node=NODE,
            payload={"missing": missing},
        )
    return {"missing_evidence": missing, "completed_nodes": [NODE], "current_node": NODE}


def route_after_missing_check(state: dict[str, Any]) -> str:
    if (
        state.get("missing_evidence")
        and int(state.get("corrective_rounds") or 0) < settings.max_corrective_rounds
    ):
        return "corrective_retrieval"
    return "verify_evidence"
