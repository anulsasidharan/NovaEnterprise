"""Document endpoints: list, detail, upload (validated), reindex (admin), delete (approval-gated)."""

from __future__ import annotations

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user, require_role
from app.repositories import documents as doc_repo
from app.schemas import Document, DocumentDetail, Page
from app.services import document_service

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("", response_model=Page)
async def list_documents(
    search: str = "",
    doc_type: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
):
    rows, total = await doc_repo.list_documents(db, search, doc_type, page, page_size)
    return Page(items=[Document.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)


@router.get("/{document_id}", response_model=DocumentDetail)
async def get_document(
    document_id: str, db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)
):
    doc = await doc_repo.get_document(db, document_id)
    if doc is None:
        raise HTTPException(404, "document not found")
    chunks = await doc_repo.list_chunks(db, doc.id)
    return DocumentDetail(
        **Document.model_validate(doc).model_dump(),
        content=doc.content,
        chunks=[{"id": c.id, "index": c.index, "text": c.text, "token_count": c.token_count} for c in chunks],
        entities=[{"name": e["name"], "type": e["type"]} for e in doc.entities or []],
        relationships=[
            {"source": r["source"], "type": r["type"], "target": r["target"]} for r in doc.relationships or []
        ],
    )


@router.post("/upload", response_model=Document, status_code=201)
async def upload(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    doc_type: str = Form("other"),
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_role("analyst")),
):
    result = await document_service.upload_document(file, doc_type, user.email)
    background.add_task(document_service.ingest_uploaded, result["parsed"])
    doc = await doc_repo.get_document(db, result["document_id"])
    return Document.model_validate(doc)


@router.post("/{document_id}/reindex", status_code=202)
async def reindex(
    document_id: str,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(require_role("admin")),
):
    doc = await doc_repo.get_document(db, document_id)
    if doc is None:
        raise HTTPException(404, "document not found")
    from rag.ingest import reindex_document

    background.add_task(reindex_document, doc.id)
    return {"status": "queued"}


@router.delete("/{document_id}")
async def delete(
    document_id: str,
    response: Response,
    confirm: bool = False,
    user: CurrentUser = Depends(require_role("admin")),
):
    """Approval gate: without `confirm=true` an approval request is created (202); with it the admin deletes directly (204)."""
    if not confirm:
        approval_id = await document_service.request_delete(document_id, user.email)
        response.status_code = 202
        return {"approval_request_id": approval_id, "status": "pending_approval"}
    await document_service.delete_document(document_id, user.email)
    return Response(status_code=204)
