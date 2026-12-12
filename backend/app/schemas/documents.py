"""Document management schemas — Phase 12."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: str
    filename: str
    size_bytes: int
    content_type: str
    uploaded_by: str
    uploaded_at: datetime
    status: str  # indexed | pending_delete | deleted


class DocumentListOut(BaseModel):
    items: list[DocumentOut]
    total: int


class DocumentUploadOut(BaseModel):
    document_id: str
    filename: str
    size_bytes: int
    status: str
    message: str


class ApprovalRequestOut(BaseModel):
    request_id: str
    action: str
    resource_id: str
    status: str
    message: str


class ApprovalStatusOut(BaseModel):
    resource_id: str
    pending_count: int
    approved_count: int
    rejected_count: int
    requests: list[dict[str, Any]]
