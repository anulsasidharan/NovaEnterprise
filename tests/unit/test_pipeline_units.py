"""Unit tests for the knowledge pipeline pieces: parsing, chunking, entities, relationships, cypher, time ranges."""

from __future__ import annotations

from datetime import datetime

import pytest

from rag.chunking import chunk_document, split_markdown
from rag.entity_extraction import extract_entities
from rag.graph_store import validate_read_only_cypher
from rag.parsing import parse_bytes, parse_text
from rag.relationship_extraction import extract_relationships
from rag.time_ranges import detect_time_phrase, resolve_time_range

DICTIONARY = {
    "Service": [("svc-payments-api", "Payments API")],
    "Customer": [("cust-acme", "Acme Logistics"), ("cust-delta", "Delta Retail")],
    "Team": [("team-payments", "Payments Platform")],
    "Incident": [("inc-2031", "INC-2031")],
    "Decision": [("dec-014", "ADR-014")],
}

DOC = """---
title: Postmortem INC-2031
doc_type: report
---
# Postmortem INC-2031
Owning team: Payments Platform. Service: Payments API.
## Customer impact
Customers impacted: Acme Logistics and Delta Retail.
## Decisions
ADR-014 addresses INC-2031 with PgBouncer pooling.
"""


def test_parse_front_matter():
    parsed = parse_text(DOC, filename="postmortem-inc-2031.md")
    assert parsed.title == "Postmortem INC-2031"
    assert parsed.doc_type == "report"
    assert parsed.slug == "postmortem-inc-2031"
    assert "Owning team" in parsed.content


def test_parse_rejects_unknown_extension():
    with pytest.raises(ValueError):
        parse_bytes(b"x", filename="evil.exe")


def test_chunking_is_heading_aware():
    sections = split_markdown(parse_text(DOC, filename="d.md").content)
    assert [h for h, _ in sections][:2] == ["Postmortem INC-2031", "Customer impact"]
    chunks = chunk_document(
        document_id="d",
        slug="postmortem-inc-2031",
        title="Postmortem INC-2031",
        doc_type="report",
        content=parse_text(DOC, filename="d.md").content,
    )
    assert chunks[0].id == "postmortem-inc-2031#chunk0"
    assert all(c.metadata["kind"] == "chunk" for c in chunks)
    assert chunks[1].metadata["locator"] == "doc:postmortem-inc-2031#chunk1"


def test_entity_extraction_dictionary_and_patterns():
    names = {(e.type, e.name) for e in extract_entities(DOC, DICTIONARY)}
    assert ("Service", "Payments API") in names
    assert ("Customer", "Acme Logistics") in names
    assert ("Incident", "INC-2031") in names
    assert ("Decision", "ADR-014") in names
    ids = {e.name: e.id for e in extract_entities(DOC, DICTIONARY)}
    assert ids["INC-2031"] == "inc-2031"


def test_relationship_extraction_rules():
    entities = extract_entities(DOC, DICTIONARY)
    rels = {(r.source, r.type, r.target) for r in extract_relationships(DOC, entities)}
    assert ("ADR-014", "ADDRESSES", "INC-2031") in rels
    assert ("INC-2031", "IMPACTED", "Acme Logistics") in rels
    assert ("INC-2031", "AFFECTED", "Payments API") in rels
    assert ("Payments API", "OWNED_BY", "Payments Platform") in rels


@pytest.mark.parametrize(
    "cypher",
    [
        "MATCH (n) DETACH DELETE n",
        "CREATE (n:Customer {name:'x'}) RETURN n",
        "MATCH (n) SET n.x = 1 RETURN n",
        "MATCH (n) RETURN n; MATCH (m) RETURN m",
        "CALL dbms.components()",
        "RETURN 1 MERGE (n) RETURN n",
    ],
)
def test_cypher_validator_rejects_writes(cypher):
    assert not validate_read_only_cypher(cypher)[0]


def test_cypher_validator_accepts_reads():
    assert validate_read_only_cypher(
        "MATCH (s:Service)-[:OWNED_BY]->(t:Team) RETURN s.name, t.name LIMIT 10"
    )[0]


def test_time_range_last_quarter():
    tr = resolve_time_range("last quarter", now=datetime(2026, 9, 10))
    assert (tr.start, tr.end) == ("2026-04-01", "2026-07-01")
    tr = resolve_time_range("Q1 2026", now=datetime(2026, 9, 10))
    assert (tr.start, tr.end) == ("2026-01-01", "2026-04-01")
    tr = resolve_time_range("last quarter", now=datetime(2026, 2, 1))
    assert (tr.start, tr.end) == ("2025-10-01", "2026-01-01")
    assert detect_time_phrase("What happened last quarter?") == "last quarter"
    assert resolve_time_range(None) is None
