"""
Integration protocols and mock adapters — Phase 9 (P9-4).

DocumentSource   Protocol that any external data source must implement.
                 New sources come in as adapters here; the retrieval
                 architecture and agents stay the same (CLAUDE.md §10).

MockDocumentSource        Returns pre-defined mock documents; used in tests
                          and offline mode.
FileSystemDocumentSource  Reads from a local directory (sample_data/).
                          Also used in make demo and make ingest.

The module is not required for the core demo to run — it is an optional
extension point.  Import it only when explicitly needed.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator, Protocol, runtime_checkable

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data type
# ---------------------------------------------------------------------------

@dataclass
class DocumentRecord:
    """A single document as returned by a DocumentSource."""
    id: str
    title: str
    content: str
    source_uri: str
    metadata: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------

@runtime_checkable
class DocumentSource(Protocol):
    """
    Protocol for all external document sources.

    Implementors provide two methods:
    - list_documents() → iterator of DocumentRecord metadata (no content)
    - fetch(doc_id) → full DocumentRecord with content

    New integrations (SharePoint, Confluence, S3, etc.) implement this
    protocol without touching the retrieval or agent code.
    """

    def list_documents(self) -> Iterator[DocumentRecord]: ...

    def fetch(self, doc_id: str) -> DocumentRecord | None: ...


# ---------------------------------------------------------------------------
# Mock adapter (tests and offline mode)
# ---------------------------------------------------------------------------

_MOCK_DOCUMENTS: list[DocumentRecord] = [
    DocumentRecord(
        id="mock-001",
        title="Q3 Reliability Summary",
        content=(
            "The Payments API experienced three incidents in Q3 2024. "
            "P1-INC-001 caused 2 hours of downtime on September 15. "
            "The root cause was a misconfigured circuit breaker. "
            "ADR-007 was adopted mandating circuit breakers on all external API calls."
        ),
        source_uri="mock://reliability-summary",
        metadata={"type": "report", "quarter": "Q3-2024"},
    ),
    DocumentRecord(
        id="mock-002",
        title="Data Retention Policy",
        content=(
            "All customer data is retained for 90 days after the end of an active "
            "subscription.  Logs are retained for 180 days. "
            "Backup snapshots are kept for 7 years for compliance purposes."
        ),
        source_uri="mock://data-retention-policy",
        metadata={"type": "policy"},
    ),
    DocumentRecord(
        id="mock-003",
        title="Payments API Postmortem — P1-INC-001",
        content=(
            "Incident: Payments API outage, September 15 2024, 14:00–16:00 UTC.\n"
            "Root cause: circuit breaker threshold set to 100% in staging config "
            "was accidentally promoted to production.\n"
            "Impact: 847 transactions failed; Acme Corp and TechStart Inc affected.\n"
            "Action items: ADR-007, automated config diff in CI pipeline."
        ),
        source_uri="mock://postmortem-inc-001",
        metadata={"type": "postmortem", "incident_id": "P1-INC-001"},
    ),
]

_MOCK_INDEX: dict[str, DocumentRecord] = {d.id: d for d in _MOCK_DOCUMENTS}


class MockDocumentSource:
    """
    Returns pre-defined mock documents.

    Used in tests and offline demos.  Does not touch the filesystem.
    """

    def list_documents(self) -> Iterator[DocumentRecord]:
        yield from _MOCK_DOCUMENTS

    def fetch(self, doc_id: str) -> DocumentRecord | None:
        return _MOCK_INDEX.get(doc_id)


# ---------------------------------------------------------------------------
# Filesystem adapter (sample_data/documents/)
# ---------------------------------------------------------------------------

class FileSystemDocumentSource:
    """
    Reads .md / .txt / .pdf files from a local directory.

    Parameters
    ----------
    root_dir : Path
        Directory to scan.  Default: sample_data/documents/
    extensions : tuple[str, ...]
        File extensions to include.
    """

    def __init__(
        self,
        root_dir: Path | str | None = None,
        extensions: tuple[str, ...] = (".md", ".txt"),
    ) -> None:
        if root_dir is None:
            root_dir = Path("sample_data") / "documents"
        self._root = Path(root_dir)
        self._extensions = extensions

    def list_documents(self) -> Iterator[DocumentRecord]:
        if not self._root.is_dir():
            logger.warning("FileSystemDocumentSource: directory not found: %s", self._root)
            return
        for path in sorted(self._root.rglob("*")):
            if path.suffix.lower() in self._extensions and path.is_file():
                yield DocumentRecord(
                    id=str(path.relative_to(self._root)),
                    title=path.stem.replace("-", " ").replace("_", " ").title(),
                    content="",  # content is loaded lazily by fetch()
                    source_uri=str(path),
                    metadata={"extension": path.suffix, "size_bytes": path.stat().st_size},
                )

    def fetch(self, doc_id: str) -> DocumentRecord | None:
        path = self._root / doc_id
        if not path.is_file():
            logger.warning("FileSystemDocumentSource.fetch: not found: %s", path)
            return None
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
            return DocumentRecord(
                id=doc_id,
                title=path.stem.replace("-", " ").replace("_", " ").title(),
                content=content,
                source_uri=str(path),
                metadata={"extension": path.suffix, "size_bytes": path.stat().st_size},
            )
        except Exception:
            logger.exception("FileSystemDocumentSource.fetch failed for %s", path)
            return None
