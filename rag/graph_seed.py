"""Build the knowledge graph from sample_data (and emit the equivalent Cypher for Neo4j Browser).

Relationships (exactly the model from the spec):
    (Customer)-[:USES]->(Service)
    (Service)-[:OWNED_BY]->(Team)
    (Employee)-[:MEMBER_OF]->(Team)
    (Incident)-[:AFFECTED]->(Service)
    (Incident)-[:IMPACTED]->(Customer)
    (Decision)-[:ADDRESSES]->(Incident)
    (Project)-[:IMPROVES]->(Service)
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from app.core.config import settings
from rag.graph_store import Edge, GraphStoreService, Node, get_graph_store

logger = logging.getLogger(__name__)


def _load(name: str) -> list[dict[str, Any]]:
    path = Path(settings.sample_data_dir) / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def build_graph_elements() -> tuple[list[Node], list[Edge]]:
    nodes: list[Node] = []
    edges: list[Edge] = []

    def edge(src: str, rel: str, dst: str, **props: Any) -> None:
        edges.append(Edge(id=f"{src}-{rel}-{dst}", source=src, target=dst, type=rel, properties=props))

    for t in _load("teams.json"):
        nodes.append(Node(t["id"], "Team", {"id": t["id"], "name": t["name"], "focus": t["focus"]}))
    for e in _load("employees.json"):
        nodes.append(Node(e["id"], "Employee", {"id": e["id"], "name": e["name"], "title": e["title"]}))
        if e.get("team_id"):
            edge(e["id"], "MEMBER_OF", e["team_id"])
    for s in _load("services.json"):
        nodes.append(
            Node(
                s["id"],
                "Service",
                {"id": s["id"], "name": s["name"], "tier": s["tier"], "status": s["status"]},
            )
        )
        if s.get("owning_team_id"):
            edge(s["id"], "OWNED_BY", s["owning_team_id"])
    for c in _load("customers.json"):
        nodes.append(
            Node(
                c["id"],
                "Customer",
                {
                    "id": c["id"],
                    "name": c["name"],
                    "tier": c["tier"],
                    "region": c["region"],
                    "industry": c["industry"],
                },
            )
        )
        for sid in c.get("service_ids", []):
            edge(c["id"], "USES", sid)
    for i in _load("incidents.json"):
        nodes.append(
            Node(
                i["id"],
                "Incident",
                {
                    "id": i["id"],
                    "incident_number": i["incident_number"],
                    "title": i["title"],
                    "severity": i["severity"],
                    "started_at": i["started_at"],
                    "status": i["status"],
                    "root_cause": i.get("root_cause", "")[:200],
                },
            )
        )
        edge(i["id"], "AFFECTED", i["service_id"])
        for cid in i.get("impacted_customer_ids", []):
            edge(i["id"], "IMPACTED", cid)
    for d in _load("decisions.json"):
        nodes.append(
            Node(
                d["id"],
                "Decision",
                {
                    "id": d["id"],
                    "decision_number": d["decision_number"],
                    "title": d["title"],
                    "status": d["status"],
                    "decided_at": d.get("decided_at"),
                },
            )
        )
        for iid in d.get("incident_ids", []):
            edge(d["id"], "ADDRESSES", iid)
    for p in _load("projects.json"):
        nodes.append(Node(p["id"], "Project", {"id": p["id"], "name": p["name"], "status": p["status"]}))
        for sid in p.get("service_ids", []):
            edge(p["id"], "IMPROVES", sid)
    return nodes, edges


async def seed_graph(store: GraphStoreService | None = None, *, clear: bool = True) -> dict[str, int]:
    store = store or get_graph_store()
    if clear:
        await store.clear()
    nodes, edges = build_graph_elements()
    for n in nodes:
        await store.upsert_node(n)
    for e in edges:
        await store.upsert_relationship(e)
    logger.info("graph seeded: %d nodes, %d relationships", len(nodes), len(edges))
    return {"nodes": len(nodes), "relationships": len(edges)}


def _cypher_literal(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"


def to_cypher_script() -> str:
    """The same graph as a Cypher script students can paste into Neo4j Browser."""
    nodes, edges = build_graph_elements()
    lines = [
        "// NovaEnterprise knowledge graph seed (generated from sample_data)",
        "MATCH (n) DETACH DELETE n;",
    ]
    for label in ["Customer", "Service", "Team", "Employee", "Incident", "Decision", "Project"]:
        lines.append(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE;")
    for n in nodes:
        props = ", ".join(f"{k}: {_cypher_literal(v)}" for k, v in n.properties.items())
        lines.append(f"MERGE (n:{n.label} {{id: {_cypher_literal(n.id)}}}) SET n += {{{props}}};")
    for e in edges:
        lines.append(
            f"MATCH (a {{id: {_cypher_literal(e.source)}}}), (b {{id: {_cypher_literal(e.target)}}}) MERGE (a)-[:{e.type}]->(b);"
        )
    return "\n".join(lines) + "\n"
