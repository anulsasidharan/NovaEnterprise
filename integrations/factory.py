"""Integration factory: pick mock or real adapters from configuration.

PRODUCTION EXTENSION: add `DOCUMENT_SOURCE=confluence` etc. and return the real adapter here.
"""

from __future__ import annotations

from integrations.mock.services import MockDocumentSource, MockTicketingSystem
from integrations.protocols import DocumentSource, TicketingSystem


def get_document_source() -> DocumentSource:
    return MockDocumentSource()


def get_ticketing_system() -> TicketingSystem:
    return MockTicketingSystem()
