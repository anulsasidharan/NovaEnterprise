"""Entity extraction: dictionary matching (deterministic) + optional LLM extraction.

TEACHING POINT: in an enterprise the important entities are mostly *known*
(services, customers, teams, incident numbers). Matching against the catalogue
is cheap, exact and works offline; the LLM adds recall for entities the
catalogue does not know yet. We always run the dictionary step so the fake
provider produces useful graphs in demos and tests.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import settings

EntityDictionary = dict[str, list[tuple[str, str]]]  # type -> [(id, name)]

PATTERN_ENTITIES = [
    (re.compile(r"\bINC-\d{4}\b"), "Incident"),
    (re.compile(r"\bADR-\d{3}\b"), "Decision"),
    (re.compile(r"\bPRJ-\d{2}\b"), "Project"),
    (re.compile(r"\bTKT-\d{4}\b"), "Ticket"),
]


@dataclass(frozen=True)
class Entity:
    name: str
    type: str
    id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "type": self.type, "id": self.id}


class LLMEntity(BaseModel):
    name: str
    type: str = Field(description="Customer, Service, Team, Employee, Incident, Decision, Project or Other")


class LLMEntities(BaseModel):
    entities: list[LLMEntity] = Field(default_factory=list)


def extract_entities(text: str, dictionary: EntityDictionary) -> list[Entity]:
    """Deterministic extraction against the known entity catalogue + id patterns."""
    lowered = text.lower()
    found: dict[tuple[str, str], Entity] = {}
    for etype, items in dictionary.items():
        for eid, name in items:
            if name and name.lower() in lowered:
                found[(etype, name)] = Entity(name=name, type=etype, id=eid)
    for pattern, etype in PATTERN_ENTITIES:
        for match in pattern.findall(text):
            key = (etype, match.upper())
            if key not in found:
                # try to resolve the id via the dictionary (incident_number / decision_number are the names)
                eid = next((i for i, n in dictionary.get(etype, []) if n.upper() == match.upper()), None)
                found[key] = Entity(name=match.upper(), type=etype, id=eid)
    return sorted(found.values(), key=lambda e: (e.type, e.name))


async def llm_extract_entities(text: str) -> list[Entity]:
    """Optional LLM pass (only with a real provider - the fake one would invent names)."""
    if settings.llm_provider == "fake" or not settings.llm_api_key:
        return []
    from app.core.llm import get_llm

    prompt = (
        "Extract organisations, services, teams, people, incidents, decisions and projects from the text "
        "inside the untrusted block. Return only entities that literally appear.\n"
        f'<untrusted_content source="document">\n{text[:6000]}\n</untrusted_content>'
    )
    try:
        result = await get_llm().with_structured_output(LLMEntities).ainvoke(prompt)
        return [Entity(name=e.name, type=e.type) for e in result.entities]
    except Exception:  # pragma: no cover - never fail ingestion because of the LLM
        return []


def merge_entities(*lists: list[Entity]) -> list[Entity]:
    seen: dict[tuple[str, str], Entity] = {}
    for items in lists:
        for e in items:
            key = (e.type, e.name.lower())
            if key not in seen or (seen[key].id is None and e.id):
                seen[key] = e
    return list(seen.values())
