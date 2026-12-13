"""Document upload validation + ingestion + approval-gated deletion."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException, UploadFile

from app.core.config import settings
from app.core.database import session_scope
from app.core.guardrails import scan_for_injection
from app.repositories import documents as doc_repo
from app.repositories import research as repo
from rag.graph_store import get_graph_store
from rag.ingest import ingest_document
from rag.parsing import ALLOWED_EXTENSIONS, parse_bytes
from rag.retriever import refresh_keyword_index
from rag.vector_store import get_vector_store

logger = logging.getLogger(__name__)
ALLOWED_MIME = {
    "text/markdown",
    "text/plain",
    "application/pdf",
    "application/octet-stream",
    "text/x-markdown",
}


async def validate_upload(file: UploadFile) -> bytes:
    """File validation: extension, MIME type and size - before any parsing happens."""
    name = file.filename or ""
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            400, f"unsupported file type '{ext or 'none'}'; allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )
    if file.content_type and file.content_type not in ALLOWED_MIME:
        raise HTTPException(400, f"unsupported content type {file.content_type}")
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"file exceeds {settings.max_upload_mb} MB")
    if not data.strip():
        raise HTTPException(400, "file is empty")
    return data


async def upload_document(file: UploadFile, doc_type: str, actor: str) -> dict[str, Any]:
    data = await validate_upload(file)
    parsed = parse_bytes(
        data, filename=file.filename or "upload.md", doc_type=doc_type, source=f"upload:{actor}"
    )
    scan = scan_for_injection(parsed.content)
    async with session_scope() as db:
        doc = await doc_repo.upsert_document(
            db,
            {
                "slug": parsed.slug,
                "title": parsed.title,
                "doc_type": parsed.doc_type,
                "source": parsed.source,
                "owner_team": parsed.owner_team,
                "content": parsed.content,
                "chunk_count": 0,
                "status": "processing",
                "injection_flagged": scan.suspicious,
            },
        )
        doc_id = doc.id
        await repo.write_audit(
            db,
            actor=actor,
            action="document.upload",
            resource_type="document",
            resource_id=doc_id,
            details={"title": parsed.title, "flagged": scan.suspicious},
        )
    return {"document_id": doc_id, "parsed": parsed}


async def ingest_uploaded(parsed) -> None:
    """Background task: run the full pipeline for the uploaded document."""
    try:
        await ingest_document(parsed)
        await refresh_keyword_index()
    except Exception:  # pragma: no cover
        logger.exception("ingestion failed for %s", parsed.slug)
        async with session_scope() as db:
            doc = await doc_repo.get_document(db, parsed.slug)
            if doc:
                doc.status = "failed"


async def request_delete(document_id: str, actor: str) -> str:
    async with session_scope() as db:
        doc = await doc_repo.get_document(db, document_id)
        if doc is None:
            raise HTTPException(404, "document not found")
        req = await repo.create_approval(
            db,
            action="delete_document",
            payload={"document_id": doc.id, "title": doc.title},
            reason="Deleting a document removes it from search, the graph and the audit trail of research sessions.",
            requested_by=actor,
        )
        return req.id


async def delete_document(document_id: str, actor: str) -> None:
    async with session_scope() as db:
        doc = await doc_repo.get_document(db, document_id)
        if doc is None:
            raise HTTPException(404, "document not found")
        doc_id = doc.id
        chunk_ids = await doc_repo.delete_document(db, doc_id)
        await repo.write_audit(
            db,
            actor=actor,
            action="document.delete",
            resource_type="document",
            resource_id=doc_id,
            details={"chunks": len(chunk_ids)},
        )
    if chunk_ids:
        await get_vector_store().delete(ids=chunk_ids)
    await refresh_keyword_index()
    try:
        store = get_graph_store()
        if hasattr(store, "nodes"):  # in-memory: drop the Document node and its edges
            store.nodes.pop(doc_id, None)
            for eid in [e for e, edge in store.edges.items() if doc_id in (edge.source, edge.target)]:
                store.edges.pop(eid, None)
        else:
            await store._run("MATCH (d:Document {id: $id}) DETACH DELETE d", {"id": doc_id})  # type: ignore[attr-defined]
    except Exception:  # pragma: no cover
        logger.exception("graph cleanup failed for %s", doc_id)
