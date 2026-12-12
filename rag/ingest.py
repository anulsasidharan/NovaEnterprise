"""
Document parsing and chunking — Phase 6 (P6-1).

parse_document(path)   → raw text
chunk_text(text, ...)  → list[DocumentChunk]
load_documents(dir)    → list[DocumentChunk] (all files in a directory)

Supported formats: .md, .txt  (PDF gracefully skipped with a warning)
Chunk strategy: sliding window with overlap.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CHUNK_SIZE = 512          # characters per chunk
CHUNK_OVERLAP = 64        # overlap between consecutive chunks
MIN_CHUNK_LENGTH = 50     # discard chunks shorter than this

SUPPORTED_EXTENSIONS = {".md", ".txt"}


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class DocumentChunk:
    """One chunk of a document, ready to be embedded and stored."""
    id: str                               # e.g. "doc-001-chunk-003"
    source_file: str                      # relative path from project root
    chunk_index: int                      # 0-based index within the document
    content: str                          # the chunk text
    metadata: dict = field(default_factory=dict)  # title, extension, etc.


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def parse_document(path: Path) -> Optional[str]:
    """
    Read a document and return its text.
    Returns None if the file format is unsupported or the file is empty.
    """
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        if suffix == ".pdf":
            logger.warning("PDF support requires pypdf; skipping %s", path.name)
        else:
            logger.debug("Unsupported file type %s — skipping %s", suffix, path.name)
        return None

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        logger.error("Could not read %s: %s", path, exc)
        return None

    return text.strip() or None


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------

def _split_sentences(text: str) -> list[str]:
    """Split text into sentence-like pieces preserving paragraph structure."""
    paragraphs = re.split(r"\n{2,}", text)
    sentences: list[str] = []
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        # split on sentence-ending punctuation followed by whitespace
        parts = re.split(r"(?<=[.!?])\s+", para)
        sentences.extend(p.strip() for p in parts if p.strip())
    return sentences


def chunk_text(
    text: str,
    source_file: str,
    doc_id: str,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
    min_length: int = MIN_CHUNK_LENGTH,
) -> list[DocumentChunk]:
    """
    Slide a window of `chunk_size` characters over `text` with `chunk_overlap`.
    Returns a list of DocumentChunk objects.
    """
    if not text.strip():
        return []

    # Try to split on sentence boundaries for cleaner chunks
    sentences = _split_sentences(text)
    if not sentences:
        return []

    chunks: list[DocumentChunk] = []
    current: list[str] = []
    current_len = 0
    chunk_idx = 0

    for sentence in sentences:
        sentence_len = len(sentence)
        if current_len + sentence_len > chunk_size and current:
            # Emit the current chunk
            content = " ".join(current)
            if len(content) >= min_length:
                chunks.append(DocumentChunk(
                    id=f"{doc_id}-chunk-{chunk_idx:03d}",
                    source_file=source_file,
                    chunk_index=chunk_idx,
                    content=content,
                    metadata={"doc_id": doc_id, "source_file": source_file},
                ))
                chunk_idx += 1

            # Overlap: keep last few sentences to preserve context
            overlap_len = 0
            overlap_sentences: list[str] = []
            for s in reversed(current):
                if overlap_len + len(s) <= chunk_overlap:
                    overlap_sentences.insert(0, s)
                    overlap_len += len(s)
                else:
                    break
            current = overlap_sentences
            current_len = overlap_len

        current.append(sentence)
        current_len += sentence_len

    # Emit the final chunk
    if current:
        content = " ".join(current)
        if len(content) >= min_length:
            chunks.append(DocumentChunk(
                id=f"{doc_id}-chunk-{chunk_idx:03d}",
                source_file=source_file,
                chunk_index=chunk_idx,
                content=content,
                metadata={"doc_id": doc_id, "source_file": source_file},
            ))

    return chunks


# ---------------------------------------------------------------------------
# Directory loading
# ---------------------------------------------------------------------------

def _doc_id_from_path(path: Path, base_dir: Path) -> str:
    """Generate a stable doc_id from the file path relative to base_dir."""
    rel = path.relative_to(base_dir)
    # strip extension and convert separators to dashes
    stem = str(rel.with_suffix("")).replace("\\", "/").replace("/", "-").replace(" ", "-")
    return stem.lower()


def load_documents(
    directory: Path,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[DocumentChunk]:
    """
    Recursively scan `directory` for supported documents, parse and chunk each one.
    Returns a flat list of all DocumentChunk objects, ordered by file then chunk index.
    """
    directory = Path(directory)
    if not directory.exists():
        logger.warning("Document directory %s does not exist — returning empty list", directory)
        return []

    all_chunks: list[DocumentChunk] = []
    files = sorted(directory.rglob("*"))

    for path in files:
        if not path.is_file():
            continue
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        text = parse_document(path)
        if text is None:
            continue

        doc_id = _doc_id_from_path(path, directory)
        source_file = str(path.relative_to(directory.parent)).replace("\\", "/")
        chunks = chunk_text(
            text,
            source_file=source_file,
            doc_id=doc_id,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        logger.debug("Loaded %s → %d chunks", path.name, len(chunks))
        all_chunks.extend(chunks)

    logger.info("Loaded %d chunks from %d files in %s", len(all_chunks), len(files), directory)
    return all_chunks
