"""Knowledge pipeline: Document -> Parsing -> Semantic chunking -> Entity extraction ->
Relationship extraction -> Embeddings -> (Qdrant + PostgreSQL + Neo4j).

Every document is treated as UNTRUSTED content: it is scanned for prompt-injection
patterns and flagged (`injection_flagged`), but still indexed as data.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from app.core.config import settings
from app.core.database import session_scope
from app.core.guardrails import scan_for_injection
from app.repositories import documents as doc_repo
from app.repositories import domain as domain_repo
from rag.chunking import chunk_document, estimate_tokens
from rag.entity_extraction import EntityDictionary, extract_entities, llm_extract_entities, merge_entities
from rag.graph_store import Edge, Node, get_graph_store
from rag.parsing import ParsedDocument, parse_file
from rag.relationship_extraction import extract_relationships, llm_extract_relationships
from rag.retriever import refresh_keyword_index
from rag.vector_store import VectorDocument, get_vector_store

logger = logging.getLogger(__name__)


def document_id_for(slug: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"nova-document:{slug}"))


def load_document_files(directory: Path | None = None) -> list[ParsedDocument]:
    docs_dir = directory or Path(settings.sample_data_dir) / "documents"
    return [parse_file(p) for p in sorted(docs_dir.glob("*.md")) + sorted(docs_dir.glob("*.txt"))]


async def _entity_dictionary() -> EntityDictionary:
    async with session_scope() as db:
        return await domain_repo.entity_dictionary(db)


async def ingest_document(parsed: ParsedDocument, dictionary: EntityDictionary | None = None) -> dict:
    """Index ONE document into DB + vector store + graph. Idempotent by slug."""
    dictionary = dictionary if dictionary is not None else await _entity_dictionary()
    scan = scan_for_injection(parsed.content)
    async with session_scope() as db:
        existing = await doc_repo.get_document(db, parsed.slug)
        doc_id = existing.id if existing else document_id_for(parsed.slug)

    entities = merge_entities(
        extract_entities(parsed.content, dictionary), await llm_extract_entities(parsed.content)
    )
    relationships = extract_relationships(parsed.content, entities) + await llm_extract_relationships(
        parsed.content, entities
    )
    chunks = chunk_document(
        document_id=doc_id,
        slug=parsed.slug,
        title=parsed.title,
        doc_type=parsed.doc_type,
        content=parsed.content,
    )

    async with session_scope() as db:
        doc = await doc_repo.upsert_document(
            db,
            {
                "id": doc_id,
                "slug": parsed.slug,
                "title": parsed.title,
                "doc_type": parsed.doc_type,
                "source": parsed.source,
                "owner_team": parsed.owner_team,
                "content": parsed.content,
                "chunk_count": len(chunks),
                "status": "indexed",
                "injection_flagged": scan.suspicious,
                "entities": [e.to_dict() for e in entities],
                "relationships": [r.to_dict() for r in relationships],
            },
        )
        await doc_repo.replace_chunks(
            db,
            doc.id,
            [
                {
                    "id": c.id,
                    "index": c.index,
                    "heading": c.heading,
                    "text": c.text,
                    "token_count": estimate_tokens(c.text),
                }
                for c in chunks
            ],
        )

    store = get_vector_store()
    await store.delete(ids=[c.id for c in chunks])
    await store.add_documents([VectorDocument(id=c.id, text=c.text, metadata=c.metadata) for c in chunks])

    graph = get_graph_store()
    await graph.upsert_node(
        Node(
            doc_id,
            "Document",
            {"id": doc_id, "title": parsed.title, "slug": parsed.slug, "doc_type": parsed.doc_type},
        )
    )
    for e in entities:
        if e.id:
            await graph.upsert_relationship(Edge(f"{doc_id}-MENTIONS-{e.id}", doc_id, e.id, "MENTIONS"))
    if scan.suspicious:
        logger.warning("document %s flagged for prompt-injection patterns: %s", parsed.slug, scan.findings)
    return {
        "document_id": doc_id,
        "chunks": len(chunks),
        "entities": len(entities),
        "relationships": len(relationships),
        "flagged": scan.suspicious,
    }


async def ingest_documents(directory: Path | None = None, *, reset: bool = True) -> dict[str, int]:
    """Ingest every sample document. Called at startup in DEMO_MODE and by scripts/ingest.py."""
    parsed_docs = load_document_files(directory)
    if reset:
        await get_vector_store().delete(all_documents=True)
    dictionary = await _entity_dictionary()
    totals = {"documents": 0, "chunks": 0, "entities": 0, "relationships": 0, "flagged": 0}
    for parsed in parsed_docs:
        result = await ingest_document(parsed, dictionary)
        totals["documents"] += 1
        totals["chunks"] += result["chunks"]
        totals["entities"] += result["entities"]
        totals["relationships"] += result["relationships"]
        totals["flagged"] += int(result["flagged"])
    await refresh_keyword_index()
    logger.info("ingested documents: %s", totals)
    return totals


async def reindex_document(document_id: str) -> dict:
    from rag.parsing import parse_text

    async with session_scope() as db:
        doc = await doc_repo.get_document(db, document_id)
        if doc is None:
            raise ValueError("document not found")
        parsed = parse_text(doc.content, filename=f"{doc.slug}.md", doc_type=doc.doc_type, source=doc.source)
        parsed.slug = doc.slug
        parsed.title = doc.title
        parsed.owner_team = doc.owner_team
    result = await ingest_document(parsed)
    await refresh_keyword_index()
    return result
