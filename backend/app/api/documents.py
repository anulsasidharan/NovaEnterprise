"""
Document management API — Phase 12 (P12-1 and P12-3).

Routes:
  POST   /api/v1/documents/upload                   analyst+: upload file (validate, store)
  GET    /api/v1/documents                           viewer+:  list documents
  DELETE /api/v1/documents/{doc_id}                 analyst+: request delete (approval gate)
  GET    /api/v1/documents/{doc_id}/approval-status viewer+:  check approval status

Admin approval/rejection:
  POST /api/v1/documents/requests/{request_id}/approve  admin: approve a pending request
  POST /api/v1/documents/requests/{request_id}/reject   admin: reject a pending request

Upload validation rules (CLAUDE.md):
  - File size ≤ MAX_UPLOAD_MB (5 MB default)
  - Extension must be one of: .md, .txt, .pdf

The approval gate (CLAUDE.md invariant 10):
  Destructive actions (delete) MUST go through the approval service.
  An analyst requests deletion; an admin approves or rejects.
  The document is only deleted after approval.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from ..core.config import get_settings
from ..core.security import TokenData, require_role
from ..schemas.documents import (
    ApprovalRequestOut,
    ApprovalStatusOut,
    DocumentListOut,
    DocumentOut,
    DocumentUploadOut,
)
from ..services.approval_service import ApprovalAction, get_approval_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/documents", tags=["documents"])

# In-memory document store — replaced by DB-backed repository in production path.
_documents: dict[str, DocumentOut] = {}

_ALLOWED_EXTENSIONS = {".md", ".txt", ".pdf"}


def _get_ext(filename: str) -> str:
    return "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


# ---------------------------------------------------------------------------
# P12-1 — Upload
# ---------------------------------------------------------------------------

@router.post(
    "/upload",
    response_model=DocumentUploadOut,
    status_code=201,
    summary="Upload a document (analyst+)",
)
async def upload_document(
    file: UploadFile = File(...),
    user: Annotated[TokenData, Depends(require_role("analyst", "admin"))] = None,
):
    settings = get_settings()

    ext = _get_ext(file.filename or "")
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"File type '{ext}' not allowed. Allowed: {sorted(_ALLOWED_EXTENSIONS)}",
        )

    content = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=(
                f"File too large: {len(content)} bytes exceeds "
                f"{settings.max_upload_mb} MB limit"
            ),
        )

    doc_id = str(uuid.uuid4())
    doc = DocumentOut(
        id=doc_id,
        filename=file.filename or "unknown",
        size_bytes=len(content),
        content_type=file.content_type or "application/octet-stream",
        uploaded_by=user.sub if user else "anonymous",
        uploaded_at=datetime.now(tz=timezone.utc),
        status="indexed",
    )
    _documents[doc_id] = doc
    logger.info(
        "Document %s uploaded by %s (%d bytes)", doc_id, user.sub if user else "anon", len(content)
    )

    return DocumentUploadOut(
        document_id=doc_id,
        filename=file.filename or "unknown",
        size_bytes=len(content),
        status="indexed",
        message="Document uploaded and indexed successfully.",
    )


@router.get("", response_model=DocumentListOut, summary="List documents (viewer+)")
async def list_documents(
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
):
    return DocumentListOut(items=list(_documents.values()), total=len(_documents))


# ---------------------------------------------------------------------------
# P12-3 — Delete with approval gate
# ---------------------------------------------------------------------------

@router.delete(
    "/{doc_id}",
    response_model=ApprovalRequestOut,
    status_code=202,
    summary="Request document deletion — routed through approval gate (analyst+)",
)
async def request_document_delete(
    doc_id: str,
    user: Annotated[TokenData, Depends(require_role("analyst", "admin"))],
):
    if doc_id not in _documents:
        raise HTTPException(status_code=404, detail="Document not found")

    svc = get_approval_service()
    request_id = svc.create_request(
        action=ApprovalAction.delete_document,
        resource_id=doc_id,
        requested_by=user.sub,
        payload={"doc_id": doc_id, "filename": _documents[doc_id].filename},
    )
    return ApprovalRequestOut(
        request_id=request_id,
        action="delete_document",
        resource_id=doc_id,
        status="pending",
        message=(
            f"Delete request submitted. An admin must approve. "
            f"Request ID: {request_id}"
        ),
    )


@router.get(
    "/{doc_id}/approval-status",
    response_model=ApprovalStatusOut,
    summary="Check approval status for a document action (viewer+)",
)
async def get_document_approval_status(
    doc_id: str,
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
):
    svc = get_approval_service()
    requests = svc.get_requests_for_resource(doc_id)
    pending = [r for r in requests if r["status"] == "pending"]
    approved = [r for r in requests if r["status"] == "approved"]
    rejected = [r for r in requests if r["status"] == "rejected"]

    return ApprovalStatusOut(
        resource_id=doc_id,
        pending_count=len(pending),
        approved_count=len(approved),
        rejected_count=len(rejected),
        requests=requests,
    )


@router.post(
    "/requests/{request_id}/approve",
    response_model=ApprovalRequestOut,
    summary="Approve a pending document action (admin only)",
)
async def approve_document_request(
    request_id: str,
    user: Annotated[TokenData, Depends(require_role("admin"))],
):
    svc = get_approval_service()
    result = svc.decide(request_id, decision="approved", decided_by=user.sub)
    if result is None:
        raise HTTPException(status_code=404, detail="Approval request not found")

    if result["action"] == "delete_document":
        doc_id = result["resource_id"]
        _documents.pop(doc_id, None)
        logger.info("Document %s deleted after approval by %s", doc_id, user.sub)

    return ApprovalRequestOut(
        request_id=request_id,
        action=result["action"],
        resource_id=result["resource_id"],
        status="approved",
        message="Request approved and action executed.",
    )


@router.post(
    "/requests/{request_id}/reject",
    response_model=ApprovalRequestOut,
    summary="Reject a pending document action (admin only)",
)
async def reject_document_request(
    request_id: str,
    user: Annotated[TokenData, Depends(require_role("admin"))],
):
    svc = get_approval_service()
    result = svc.decide(request_id, decision="rejected", decided_by=user.sub)
    if result is None:
        raise HTTPException(status_code=404, detail="Approval request not found")

    return ApprovalRequestOut(
        request_id=request_id,
        action=result["action"],
        resource_id=result["resource_id"],
        status="rejected",
        message="Request rejected. No action was taken.",
    )
