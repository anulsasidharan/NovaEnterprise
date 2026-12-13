"""Node 11: citation verification - every [n] marker must resolve to real evidence. Then finish."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from agents.nodes.common import tracer_for
from memory.memory_service import memory_service

NODE = "verify_citations"
_MARKER = re.compile(r"\[(\d+)\]")


def check_citations(
    text: str, citations: list[dict[str, Any]], evidence: list[dict[str, Any]]
) -> dict[str, Any]:
    evidence_ids = {e["id"] for e in evidence}
    by_label = {c["label"]: c for c in citations}
    markers = _MARKER.findall(text or "")
    invalid = []
    for m in markers:
        cit = by_label.get(m)
        if cit is None or cit["evidence_id"] not in evidence_ids:
            invalid.append(f"[{m}]")
    return {"total": len(markers), "valid": len(markers) - len(invalid), "invalid": sorted(set(invalid))}


async def verify_citations(state: dict[str, Any]) -> dict[str, Any]:
    tracer = tracer_for(state)
    answer = dict(state.get("answer") or {})
    async with tracer.node(NODE):
        check = check_citations(
            answer.get("text", ""), answer.get("citations", []), state.get("evidence") or []
        )
        if check["invalid"]:
            # strip dangling markers so the reader is never sent to a non-existent source
            for bad in check["invalid"]:
                answer["text"] = answer.get("text", "").replace(bad, "")
            answer.setdefault("caveats", []).append(
                f"Removed unresolved citations: {', '.join(check['invalid'])}"
            )
        await memory_service.index_research(state["session_id"], state["question"], answer.get("text"))
        started = datetime.fromisoformat(state["started_at"])
        finished = datetime.now(UTC)
        await tracer.record(
            "workflow_completed",
            f"citations {check['valid']}/{check['total']} valid",
            node=NODE,
            payload=check,
        )
    return {
        "answer": answer,
        "citation_check": check,
        "status": "completed",
        "finished_at": finished.isoformat(),
        "duration_ms": int((finished - started).total_seconds() * 1000),
        "completed_nodes": [NODE],
        "current_node": NODE,
    }
