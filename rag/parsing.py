"""Document parsing: markdown / text / PDF -> plain text + metadata.

TEACHING POINT: parsing is the first, least glamorous and most important step
of a knowledge pipeline. Bad parsing = bad chunks = bad retrieval.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path

ALLOWED_EXTENSIONS = {".md", ".txt", ".pdf"}
DOC_TYPES = {"policy", "meeting_notes", "architecture_decision", "runbook", "report", "contract", "other"}


@dataclass
class ParsedDocument:
    slug: str
    title: str
    doc_type: str
    source: str
    content: str
    owner_team: str | None = None
    metadata: dict = field(default_factory=dict)


def _front_matter(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---"):
        return {}, raw
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return {}, raw
    meta: dict[str, str] = {}
    for line in parts[1].strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, parts[2].strip()


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:120] or "document"


def _title_from_body(body: str, fallback: str) -> str:
    for line in body.splitlines():
        m = re.match(r"^#\s+(.*)", line)
        if m:
            return m.group(1).strip()
    return fallback


def parse_text(
    raw: str, *, filename: str, doc_type: str | None = None, source: str = "upload"
) -> ParsedDocument:
    meta, body = _front_matter(raw)
    stem = Path(filename).stem
    kind = doc_type or meta.get("doc_type") or "other"
    if kind not in DOC_TYPES:
        kind = "other"
    return ParsedDocument(
        slug=slugify(meta.get("slug") or stem),
        title=meta.get("title") or _title_from_body(body, stem.replace("-", " ").title()),
        doc_type=kind,
        source=meta.get("source") or source,
        owner_team=meta.get("owner_team"),
        content=body.strip(),
        metadata=meta,
    )


def parse_pdf(
    data: bytes, *, filename: str, doc_type: str | None = None, source: str = "upload"
) -> ParsedDocument:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages = [page.extract_text() or "" for page in reader.pages]
    text = "\n\n".join(p.strip() for p in pages if p.strip())
    return parse_text(text, filename=filename, doc_type=doc_type, source=source)


def parse_bytes(
    data: bytes, *, filename: str, doc_type: str | None = None, source: str = "upload"
) -> ParsedDocument:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"unsupported file type {ext}; allowed: {sorted(ALLOWED_EXTENSIONS)}")
    if ext == ".pdf":
        return parse_pdf(data, filename=filename, doc_type=doc_type, source=source)
    return parse_text(
        data.decode("utf-8", errors="replace"), filename=filename, doc_type=doc_type, source=source
    )


def parse_file(path: Path, source: str | None = None) -> ParsedDocument:
    return parse_bytes(
        path.read_bytes(), filename=path.name, source=source or f"sample_data/documents/{path.name}"
    )
