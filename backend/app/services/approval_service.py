"""Human-in-the-loop for administrative actions (delete document, reindex all, graph mutation)."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.core.database import session_scope
from app.core.security import CurrentUser
from app.repositories import research as repo


def approval_dict(a) -> dict[str, Any]:
    return {
        "id": a.id,
        "action": a.action,
        "payload": a.payload,
        "reason": a.reason,
        "requested_by": a.requested_by,
        "status": a.status,
        "created_at": a.created_at,
        "decided_at": a.decided_at,
        "decided_by": a.decided_by,
        "decision_note": a.decision_note,
    }


async def decide(
    approval_id: str, approved: bool, user: CurrentUser, note: str | None, request_id: str | None
) -> dict[str, Any]:
    async with session_scope() as db:
        approval = await repo.get_approval(db, approval_id)
        if approval is None:
            raise HTTPException(404, "approval request not found")
        if approval.status != "pending":
            raise HTTPException(409, f"approval already {approval.status}")
        await repo.decide_approval(db, approval, "approved" if approved else "rejected", user.email, note)
        await repo.write_audit(
            db,
            actor=user.email,
            action="approval.approved" if approved else "approval.rejected",
            resource_type="approval_request",
            resource_id=approval.id,
            details={"action": approval.action, "payload": approval.payload, "note": note},
            request_id=request_id,
        )
        action, payload = approval.action, dict(approval.payload)

    if approved:
        await _execute(action, payload, user.email)

    async with session_scope() as db:
        approval = await repo.get_approval(db, approval_id)
        return approval_dict(approval)


async def _execute(action: str, payload: dict[str, Any], actor: str) -> None:
    """Execute the approved action through the same code path a direct admin call would use."""
    from app.services import document_service

    if action == "delete_document":
        await document_service.delete_document(payload["document_id"], actor)
    elif action == "reindex_all":
        from rag.ingest import ingest_documents

        await ingest_documents()
    # graph_mutation is intentionally not executed automatically: it is documented as a manual, audited step.
