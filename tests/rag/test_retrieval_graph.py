"""Retrieval tests: hybrid document search and in-memory graph traversals."""

from __future__ import annotations

from rag.graph_store import get_graph_store
from rag.retriever import multi_query_retrieve, retrieve, rewrite_queries


async def test_hybrid_search_finds_postmortem_for_demo_query():
    evidence, info = await retrieve(
        "Payments API outage connection pool incident impacted customers", top_k=5, use_cache=False
    )
    assert evidence, "no evidence returned"
    titles = [e.title for e in evidence]
    assert any("INC-2031" in t for t in titles), titles
    assert all(e.source_type == "document" for e in evidence)
    assert evidence[0].metadata["locator"].startswith("doc:")
    assert info["mode"] == "hybrid"


async def test_keyword_mode_finds_exact_identifier():
    evidence, _ = await retrieve("ADR-016", top_k=3, mode="keyword", use_cache=False)
    assert any("ADR-016" in e.title or "ADR-016" in e.snippet for e in evidence)


async def test_semantic_mode_and_cache():
    first, info1 = await retrieve("canary deployments automated rollback", top_k=3, mode="semantic")
    second, info2 = await retrieve("canary deployments automated rollback", top_k=3, mode="semantic")
    assert info1["cache"] == "miss" and info2["cache"] == "hit"
    assert [e.id for e in first] == [e.id for e in second]
    assert any("ADR-015" in e.title for e in first)


async def test_multi_query_fusion():
    queries = rewrite_queries("what decisions prevent recurrence of Payments API incidents", ["Payments API"])
    assert len(queries) >= 2
    evidence, info = await multi_query_retrieve(queries, top_k=5)
    assert info["mode"] == "multi_query" and evidence
    assert any("ADR-" in f"{e.title} {e.snippet}" for e in evidence)


async def test_graph_traversals():
    store = get_graph_store()
    impacted = await store.impacted_customers("Payments API", "2026-04-01", "2026-07-01")
    names = {p.nodes[-1].properties["name"] for p in impacted.paths}
    assert names == {"Acme Logistics", "Borealis Bank", "Delta Retail", "Granite Insurance", "Juniper Foods"}
    assert "IMPACTED" in impacted.cypher

    team = await store.owning_team("Payments API")
    assert [p.nodes[-1].properties["name"] for p in team.paths] == ["Payments Platform"]

    decisions = await store.decisions_for_service("Payments API", "2026-04-01", "2026-07-01")
    assert {p.nodes[0].properties["decision_number"] for p in decisions.paths} == {
        "ADR-014",
        "ADR-015",
        "ADR-016",
    }

    by_incident = await store.decisions_for_incidents(["INC-2031"])
    assert [p.nodes[0].properties["decision_number"] for p in by_incident.paths] == ["ADR-014"]

    q1 = await store.incidents_for_service("Payments API", "2026-01-01", "2026-04-01")
    assert q1.paths == []

    path = await store.path_between("cust-acme", "team-payments")
    assert path.paths and len(path.paths[0].relationships) <= 4

    node, neighbours, edges = await store.node("inc-2031")
    assert node.label == "Incident" and len(neighbours) >= 4
    overview_nodes, overview_edges, counts = await store.overview()
    assert counts["Document"] >= 14 and any(e.type == "MENTIONS" for e in overview_edges)
