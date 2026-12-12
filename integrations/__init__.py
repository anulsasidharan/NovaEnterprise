"""Integrations — DocumentSource protocol and mock adapters (Phase 9 P9-4)."""
from .protocols import DocumentSource, MockDocumentSource, FileSystemDocumentSource

__all__ = ["DocumentSource", "MockDocumentSource", "FileSystemDocumentSource"]
