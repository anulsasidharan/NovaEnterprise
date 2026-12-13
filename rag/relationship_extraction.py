"""Relationship extraction from document text.

Deterministic rules (work offline) + optional LLM pass. The rules encode how
NovaEnterprise writes documents: a postmortem that names an incident and a
customer under "impact" means (Incident)-[:IMPACTED]->(Customer); a document
that names an ADR and an incident means (Decision)-[:ADDRESSES]->(Incident).
Every document also gets (Document)-[:MENTIONS]->(Entity) edges.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import settings
from rag.entity_extraction import Entity


@dataclass(frozen=True)
class Relationship:
    source: str  # entity name
    type: str
    target: str  # entity name
    source_type: str = ""
    target_type: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "type": self.type,
            "target": self.target,
            "source_type": self.source_type,
            "target_type": self.target_type,
        }


class LLMRelationship(BaseModel):
    source: str
    type: str = Field(description="USES, OWNED_BY, MEMBER_OF, AFFECTED, IMPACTED, ADDRESSES, IMPROVES")
    target: str


class LLMRelationships(BaseModel):
    relationships: list[LLMRelationship] = Field(default_factory=list)


def extract_relationships(text: str, entities: list[Entity]) -> list[Relationship]:
    lowered = text.lower()
    by_type: dict[str, list[Entity]] = {}
    for e in entities:
        by_type.setdefault(e.type, []).append(e)
    rels: set[Relationship] = set()

    incidents = by_type.get("Incident", [])
    decisions = by_type.get("Decision", [])
    customers = by_type.get("Customer", [])
    services = by_type.get("Service", [])
    teams = by_type.get("Team", [])

    # A decision document / postmortem naming both an ADR and an incident: the ADR addresses it.
    for d in decisions:
        for i in incidents:
            if re.search(
                rf"{re.escape(d.name.lower())}.{{0,400}}{re.escape(i.name.lower())}", lowered, re.S
            ) or re.search(
                rf"{re.escape(i.name.lower())}.{{0,400}}{re.escape(d.name.lower())}", lowered, re.S
            ):
                rels.add(Relationship(d.name, "ADDRESSES", i.name, "Decision", "Incident"))
    # A postmortem with an impact section naming customers.
    if incidents and customers and ("impact" in lowered or "affected" in lowered):
        primary = incidents[0]
        for c in customers:
            rels.add(Relationship(primary.name, "IMPACTED", c.name, "Incident", "Customer"))
    # Incident + service in the same document.
    if incidents and services:
        primary = incidents[0]
        rels.add(Relationship(primary.name, "AFFECTED", services[0].name, "Incident", "Service"))
    # "owning team: X" or "Owner: X" statements.
    for s in services:
        for t in teams:
            if re.search(rf"(owning team|owner|owned by)[^\n]{{0,60}}{re.escape(t.name.lower())}", lowered):
                rels.add(Relationship(s.name, "OWNED_BY", t.name, "Service", "Team"))
    return sorted(rels, key=lambda r: (r.type, r.source, r.target))


async def llm_extract_relationships(text: str, entities: list[Entity]) -> list[Relationship]:
    if settings.llm_provider == "fake" or not settings.llm_api_key or not entities:
        return []
    from app.core.llm import get_llm

    names = ", ".join(e.name for e in entities)
    prompt = (
        "Given these entities: "
        f"{names}\nExtract explicit relationships stated in the untrusted text. Types: USES, OWNED_BY, "
        "MEMBER_OF, AFFECTED, IMPACTED, ADDRESSES, IMPROVES.\n"
        f'<untrusted_content source="document">\n{text[:6000]}\n</untrusted_content>'
    )
    try:
        result = await get_llm().with_structured_output(LLMRelationships).ainvoke(prompt)
        return [Relationship(r.source, r.type.upper(), r.target) for r in result.relationships]
    except Exception:  # pragma: no cover
        return []
