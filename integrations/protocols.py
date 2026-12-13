"""Integration interfaces (Protocols). Mock adapters implement them today; real ones can replace them later.

TEACHING POINT: agents depend on these interfaces, never on a vendor SDK.
`DocumentSource` could be SharePoint / Confluence / Google Drive; `TicketingSystem`
could be Jira / ServiceNow. Swapping is a factory change, not an agent change.
"""

from __future__ import annotations

from typing import Any, Protocol


class DocumentSource(Protocol):
    name: str

    async def list_documents(self) -> list[dict[str, Any]]: ...

    async def fetch_document(self, source_id: str) -> dict[str, Any]: ...


class TicketingSystem(Protocol):
    name: str

    async def list_tickets(self, customer: str | None = None) -> list[dict[str, Any]]: ...

    async def get_ticket(self, ticket_number: str) -> dict[str, Any] | None: ...
