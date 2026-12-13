"""Document + chunk persistence."""

from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, DocumentChunk


async def list_documents(
    db: AsyncSession, search: str = "", doc_type: str = "", page: int = 1, page_size: int = 20
) -> tuple[list[Document], int]:
    stmt = select(Document)
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if search:
        like = f"%{search.lower()}%"
        stmt = stmt.where(func.lower(Document.title).like(like) | func.lower(Document.content).like(like))
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = await db.execute(stmt.order_by(Document.title).offset((page - 1) * page_size).limit(page_size))
    return list(rows.scalars()), total


async def get_document(db: AsyncSession, document_id: str) -> Document | None:
    doc = await db.get(Document, document_id)
    if doc:
        return doc
    res = await db.execute(select(Document).where(Document.slug == document_id))
    return res.scalar_one_or_none()


async def upsert_document(db: AsyncSession, data: dict) -> Document:
    res = await db.execute(select(Document).where(Document.slug == data["slug"]))
    doc = res.scalar_one_or_none()
    if doc is None:
        doc = Document(**data)
        db.add(doc)
    else:
        for k, v in data.items():
            if k != "id":  # never rewrite the primary key of an existing row
                setattr(doc, k, v)
    await db.flush()
    return doc


async def replace_chunks(db: AsyncSession, document_id: str, chunks: list[dict]) -> None:
    await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    for c in chunks:
        db.add(DocumentChunk(document_id=document_id, **c))
    await db.flush()


async def list_chunks(db: AsyncSession, document_id: str) -> list[DocumentChunk]:
    res = await db.execute(
        select(DocumentChunk).where(DocumentChunk.document_id == document_id).order_by(DocumentChunk.index)
    )
    return list(res.scalars())


async def delete_document(db: AsyncSession, document_id: str) -> list[str]:
    chunk_ids = [c.id for c in await list_chunks(db, document_id)]
    await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    await db.execute(delete(Document).where(Document.id == document_id))
    return chunk_ids


async def counts(db: AsyncSession) -> tuple[int, int]:
    docs = (await db.execute(select(func.count()).select_from(Document))).scalar_one()
    chunks = (await db.execute(select(func.count()).select_from(DocumentChunk))).scalar_one()
    return docs, chunks
