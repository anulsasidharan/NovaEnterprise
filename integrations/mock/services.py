"""Demo-safe mock adapters backed by sample_data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core.config import settings
from rag.parsing import parse_file


class MockDocumentSource:
    name = "mock-document-source"

    async def list_documents(self) -> list[dict[str, Any]]:
        docs_dir = Path(settings.sample_data_dir) / "documents"
        return [
            {"source_id": p.stem, "title": parse_file(p).title, "path": str(p)}
            for p in sorted(docs_dir.glob("*.md"))
        ]

    async def fetch_document(self, source_id: str) -> dict[str, Any]:
        path = Path(settings.sample_data_dir) / "documents" / f"{source_id}.md"
        parsed = parse_file(path)
        return {
            "source_id": source_id,
            "title": parsed.title,
            "content": parsed.content,
            "doc_type": parsed.doc_type,
        }


class MockTicketingSystem:
    name = "mock-ticketing"

    def _load(self) -> list[dict[str, Any]]:
        path = Path(settings.sample_data_dir) / "tickets.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    async def list_tickets(self, customer: str | None = None) -> list[dict[str, Any]]:
        tickets = self._load()
        return [t for t in tickets if not customer or t["customer_id"] == customer]

    async def get_ticket(self, ticket_number: str) -> dict[str, Any] | None:
        return next((t for t in self._load() if t["ticket_number"] == ticket_number), None)
