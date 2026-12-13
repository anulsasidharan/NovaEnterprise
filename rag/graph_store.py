"""Replaceable graph store: Neo4j for real deployments, in-memory for tests/demos.

TEACHING POINT: vector search answers "what text is similar?"; a graph answers
"how are things connected?". Questions like "which customers were impacted by
incidents on services owned by team X" are one traversal in a graph and a
painful multi-join in SQL / impossible with vectors alone.

Both implementations expose the same *typed* traversal helpers (impacted
customers, owning team, decisions for incidents, ...). Each helper returns the
Cypher it corresponds to, so the UI can show students the exact query even when
running without Neo4j.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from app.core.config import settings

logger = logging.getLogger(__name__)

NODE_LABELS = ["Customer", "Service", "Team", "Employee", "Incident", "Decision", "Project", "Document"]
FORBIDDEN_CYPHER = re.compile(
    r"\b(create|merge|delete|detach|set|remove|drop|call|load\s+csv|foreach|apoc\.|dbms\.)\b", re.I
)


def validate_read_only_cypher(cypher: str) -> tuple[bool, str]:
    """Allow only read queries (MATCH/OPTIONAL MATCH/WITH/RETURN/ORDER/LIMIT/WHERE/UNWIND)."""
    text = cypher.strip()
    if not text:
        return False, "empty query"
    if ";" in text.rstrip(";"):
        return False, "multiple statements are not allowed"
    if FORBIDDEN_CYPHER.search(text):
        return False, "only read-only Cypher is allowed (no CREATE/MERGE/DELETE/SET/REMOVE/CALL)"
    if not re.match(r"^(match|optional\s+match|with|unwind|return)\b", text, re.I):
        return False, "query must start with MATCH, OPTIONAL MATCH, WITH, UNWIND or RETURN"
    if "return" not in text.lower():
        return False, "query must RETURN something"
    return True, ""


@dataclass
class Node:
    id: str
    label: str
    properties: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "label": self.label, "properties": self.properties}


@dataclass
class Edge:
    id: str
    source: str
    target: str
    type: str
    properties: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "target": self.target,
            "type": self.type,
            "properties": self.properties,
        }


@dataclass
class Path:
    nodes: list[Node]
    relationships: list[Edge]

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": [n.to_dict() for n in self.nodes],
            "relationships": [r.to_dict() for r in self.relationships],
        }


@dataclass
class GraphResult:
    cypher: str
    paths: list[Path]
    params: dict[str, Any] = field(default_factory=dict)

    @property
    def node_count(self) -> int:
        return len({n.id for p in self.paths for n in p.nodes})


class GraphStoreService(Protocol):
    async def upsert_node(self, node: Node) -> None: ...

    async def upsert_relationship(self, edge: Edge) -> None: ...

    async def clear(self) -> None: ...

    async def overview(self, limit: int = 300) -> tuple[list[Node], list[Edge], dict[str, int]]: ...

    async def node(self, node_id: str) -> tuple[Node | None, list[Node], list[Edge]]: ...

    async def search(self, query: str, limit: int = 20) -> list[Node]: ...

    async def run_read_query(self, cypher: str) -> tuple[list[str], list[list[Any]], list[Path]]: ...

    async def impacted_customers(self, service: str, start: str | None, end: str | None) -> GraphResult: ...

    async def incidents_for_service(
        self, service: str, start: str | None, end: str | None
    ) -> GraphResult: ...

    async def owning_team(self, service: str) -> GraphResult: ...

    async def decisions_for_incidents(self, incident_numbers: list[str]) -> GraphResult: ...

    async def decisions_for_service(
        self, service: str, start: str | None, end: str | None
    ) -> GraphResult: ...

    async def neighbours_of(self, name: str) -> GraphResult: ...

    async def path_between(self, a: str, b: str) -> GraphResult: ...

    async def health(self) -> dict[str, Any]: ...


# --------------------------------------------------------------------------- #
# Cypher templates shared by both implementations (Neo4j executes them; memory mirrors them)
# --------------------------------------------------------------------------- #
CYPHER = {
    "impacted_customers": (
        "MATCH p=(s:Service {name: $service})<-[:AFFECTED]-(i:Incident)-[:IMPACTED]->(c:Customer)\n"
        "WHERE ($start IS NULL OR i.started_at >= $start) AND ($end IS NULL OR i.started_at < $end)\n"
        "RETURN p"
    ),
    "incidents_for_service": (
        "MATCH p=(s:Service {name: $service})<-[:AFFECTED]-(i:Incident)\n"
        "WHERE ($start IS NULL OR i.started_at >= $start) AND ($end IS NULL OR i.started_at < $end)\n"
        "RETURN p ORDER BY i.started_at"
    ),
    "owning_team": "MATCH p=(s:Service {name: $service})-[:OWNED_BY]->(t:Team) RETURN p",
    "decisions_for_incidents": (
        "MATCH p=(d:Decision)-[:ADDRESSES]->(i:Incident) WHERE i.incident_number IN $incidents RETURN p"
    ),
    "decisions_for_service": (
        "MATCH p=(d:Decision)-[:ADDRESSES]->(i:Incident)-[:AFFECTED]->(s:Service {name: $service})\n"
        "WHERE ($start IS NULL OR i.started_at >= $start) AND ($end IS NULL OR i.started_at < $end)\n"
        "RETURN p"
    ),
    "neighbours_of": "MATCH p=(n {name: $name})-[r]-(m) RETURN p LIMIT 50",
    "path_between": "MATCH p=shortestPath((a {id: $a})-[*..4]-(b {id: $b})) RETURN p",
}


def render_cypher(template: str, params: dict[str, Any]) -> str:
    """Substitute parameters for display only (execution always uses bound params)."""
    out = template
    for key, value in params.items():
        literal = "null" if value is None else (repr(value) if not isinstance(value, list) else repr(value))
        out = out.replace(f"${key}", literal)
    return out


# --------------------------------------------------------------------------- #
# In-memory implementation
# --------------------------------------------------------------------------- #
class InMemoryGraphStore:
    def __init__(self) -> None:
        self.nodes: dict[str, Node] = {}
        self.edges: dict[str, Edge] = {}

    async def upsert_node(self, node: Node) -> None:
        existing = self.nodes.get(node.id)
        if existing:
            existing.properties.update(node.properties)
            existing.label = node.label
        else:
            self.nodes[node.id] = node

    async def upsert_relationship(self, edge: Edge) -> None:
        if edge.source in self.nodes and edge.target in self.nodes:
            self.edges[edge.id] = edge

    async def clear(self) -> None:
        self.nodes.clear()
        self.edges.clear()

    async def overview(self, limit: int = 300):
        counts: dict[str, int] = {}
        for n in self.nodes.values():
            counts[n.label] = counts.get(n.label, 0) + 1
        nodes = list(self.nodes.values())[:limit]
        ids = {n.id for n in nodes}
        edges = [e for e in self.edges.values() if e.source in ids and e.target in ids]
        return nodes, edges, counts

    async def node(self, node_id: str):
        node = self.nodes.get(node_id)
        if node is None:
            return None, [], []
        edges = [e for e in self.edges.values() if node_id in (e.source, e.target)]
        neighbour_ids = {e.target if e.source == node_id else e.source for e in edges}
        return node, [self.nodes[i] for i in neighbour_ids if i in self.nodes], edges

    async def search(self, query: str, limit: int = 20) -> list[Node]:
        q = query.lower().strip()
        if not q:
            return []
        hits = [n for n in self.nodes.values() if q in _display_name(n).lower() or q in n.id.lower()]
        return hits[:limit]

    async def run_read_query(self, cypher: str):
        ok, reason = validate_read_only_cypher(cypher)
        if not ok:
            raise ValueError(reason)
        # TEACHING POINT: the in-memory store cannot execute arbitrary Cypher. Point students at Docker.
        return (
            ["message"],
            [
                [
                    "Arbitrary Cypher needs GRAPH_STORE=neo4j (docker compose up neo4j). The agents' typed traversals work in memory."
                ]
            ],
            [],
        )

    # ---- typed traversals ----
    def _by_name(self, label: str, name: str) -> Node | None:
        lname = name.lower()
        for n in self.nodes.values():
            if n.label == label and _display_name(n).lower() == lname:
                return n
        return None

    def _out(self, node_id: str, rel: str) -> list[tuple[Edge, Node]]:
        return [
            (e, self.nodes[e.target]) for e in self.edges.values() if e.source == node_id and e.type == rel
        ]

    def _in(self, node_id: str, rel: str) -> list[tuple[Edge, Node]]:
        return [
            (e, self.nodes[e.source]) for e in self.edges.values() if e.target == node_id and e.type == rel
        ]

    @staticmethod
    def _in_range(node: Node, start: str | None, end: str | None) -> bool:
        started = str(node.properties.get("started_at") or "")
        if start and started < start:
            return False
        if end and started >= end:
            return False
        return True

    async def impacted_customers(self, service, start, end) -> GraphResult:
        params = {"service": service, "start": start, "end": end}
        paths: list[Path] = []
        svc = self._by_name("Service", service)
        if svc:
            for e1, inc in self._in(svc.id, "AFFECTED"):
                if not self._in_range(inc, start, end):
                    continue
                for e2, cust in self._out(inc.id, "IMPACTED"):
                    paths.append(Path([svc, inc, cust], [e1, e2]))
        return GraphResult(CYPHER["impacted_customers"], paths, params)

    async def incidents_for_service(self, service, start, end) -> GraphResult:
        params = {"service": service, "start": start, "end": end}
        paths: list[Path] = []
        svc = self._by_name("Service", service)
        if svc:
            for e1, inc in sorted(
                self._in(svc.id, "AFFECTED"), key=lambda x: str(x[1].properties.get("started_at"))
            ):
                if self._in_range(inc, start, end):
                    paths.append(Path([svc, inc], [e1]))
        return GraphResult(CYPHER["incidents_for_service"], paths, params)

    async def owning_team(self, service) -> GraphResult:
        params = {"service": service}
        paths: list[Path] = []
        svc = self._by_name("Service", service)
        if svc:
            for e, team in self._out(svc.id, "OWNED_BY"):
                paths.append(Path([svc, team], [e]))
        return GraphResult(CYPHER["owning_team"], paths, params)

    async def decisions_for_incidents(self, incident_numbers) -> GraphResult:
        params = {"incidents": incident_numbers}
        wanted = {n.upper() for n in incident_numbers}
        paths: list[Path] = []
        for inc in self.nodes.values():
            if inc.label == "Incident" and str(inc.properties.get("incident_number", "")).upper() in wanted:
                for e, dec in self._in(inc.id, "ADDRESSES"):
                    paths.append(Path([dec, inc], [e]))
        return GraphResult(CYPHER["decisions_for_incidents"], paths, params)

    async def decisions_for_service(self, service, start, end) -> GraphResult:
        params = {"service": service, "start": start, "end": end}
        paths: list[Path] = []
        svc = self._by_name("Service", service)
        if svc:
            for e1, inc in self._in(svc.id, "AFFECTED"):
                if not self._in_range(inc, start, end):
                    continue
                for e2, dec in self._in(inc.id, "ADDRESSES"):
                    paths.append(Path([dec, inc, svc], [e2, e1]))
        return GraphResult(CYPHER["decisions_for_service"], paths, params)

    async def neighbours_of(self, name) -> GraphResult:
        params = {"name": name}
        paths: list[Path] = []
        node = next((n for n in self.nodes.values() if _display_name(n).lower() == name.lower()), None)
        if node:
            _, _, edges = await self.node(node.id)
            for e in edges[:50]:
                other = self.nodes[e.target if e.source == node.id else e.source]
                paths.append(Path([node, other], [e]))
        return GraphResult(CYPHER["neighbours_of"], paths, params)

    async def path_between(self, a, b) -> GraphResult:
        params = {"a": a, "b": b}
        if a not in self.nodes or b not in self.nodes:
            return GraphResult(CYPHER["path_between"], [], params)
        # breadth-first search, max 4 hops
        frontier = [(a, [a], [])]
        seen = {a}
        while frontier:
            current, nodes_path, edges_path = frontier.pop(0)
            if len(edges_path) >= 4:
                continue
            for e in self.edges.values():
                if current not in (e.source, e.target):
                    continue
                nxt = e.target if e.source == current else e.source
                if nxt in seen:
                    continue
                if nxt == b:
                    ids = nodes_path + [nxt]
                    return GraphResult(
                        CYPHER["path_between"], [Path([self.nodes[i] for i in ids], edges_path + [e])], params
                    )
                seen.add(nxt)
                frontier.append((nxt, nodes_path + [nxt], edges_path + [e]))
        return GraphResult(CYPHER["path_between"], [], params)

    async def health(self) -> dict[str, Any]:
        return {"status": "ok", "detail": f"memory ({len(self.nodes)} nodes, {len(self.edges)} edges)"}


def _display_name(node: Node) -> str:
    p = node.properties
    return str(
        p.get("name") or p.get("title") or p.get("incident_number") or p.get("decision_number") or node.id
    )


# --------------------------------------------------------------------------- #
# Neo4j implementation
# --------------------------------------------------------------------------- #
class Neo4jGraphStore:
    """Runs the same Cypher templates against a real Neo4j (docker compose `neo4j` or Aura)."""

    def __init__(self) -> None:
        from neo4j import AsyncGraphDatabase

        self.driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
        )
        self.database = settings.neo4j_database

    async def _run(self, cypher: str, params: dict[str, Any] | None = None):
        async with self.driver.session(database=self.database) as session:
            result = await session.run(cypher, params or {})
            return [record async for record in result]

    async def upsert_node(self, node: Node) -> None:
        props = {k: _neo_value(v) for k, v in node.properties.items()}
        await self._run(
            f"MERGE (n:{node.label} {{id: $id}}) SET n += $props", {"id": node.id, "props": props}
        )

    async def upsert_relationship(self, edge: Edge) -> None:
        await self._run(
            f"MATCH (a {{id: $a}}), (b {{id: $b}}) MERGE (a)-[r:{edge.type}]->(b) SET r += $props",
            {
                "a": edge.source,
                "b": edge.target,
                "props": {k: _neo_value(v) for k, v in edge.properties.items()},
            },
        )

    async def clear(self) -> None:
        await self._run("MATCH (n) DETACH DELETE n")

    async def overview(self, limit: int = 300):
        records = await self._run("MATCH (n) RETURN n LIMIT $limit", {"limit": limit})
        nodes = [_node_from(r["n"]) for r in records]
        ids = [n.id for n in nodes]
        rel_records = await self._run(
            "MATCH (a)-[r]->(b) WHERE a.id IN $ids AND b.id IN $ids RETURN a.id AS s, b.id AS t, r",
            {"ids": ids},
        )
        edges = [_edge_from(r["r"], r["s"], r["t"]) for r in rel_records]
        counts_records = await self._run("MATCH (n) RETURN labels(n)[0] AS label, count(n) AS c")
        counts = {r["label"]: r["c"] for r in counts_records}
        return nodes, edges, counts

    async def node(self, node_id: str):
        records = await self._run("MATCH (n {id: $id}) RETURN n", {"id": node_id})
        if not records:
            return None, [], []
        node = _node_from(records[0]["n"])
        rels = await self._run(
            "MATCH (n {id: $id})-[r]-(m) RETURN m, r, startNode(r).id AS s, endNode(r).id AS t",
            {"id": node_id},
        )
        neighbours = {r["m"]["id"]: _node_from(r["m"]) for r in rels}
        edges = [_edge_from(r["r"], r["s"], r["t"]) for r in rels]
        return node, list(neighbours.values()), edges

    async def search(self, query: str, limit: int = 20) -> list[Node]:
        records = await self._run(
            "MATCH (n) WHERE toLower(coalesce(n.name, n.title, n.incident_number, n.decision_number, n.id)) "
            "CONTAINS toLower($q) RETURN n LIMIT $limit",
            {"q": query, "limit": limit},
        )
        return [_node_from(r["n"]) for r in records]

    async def run_read_query(self, cypher: str):
        ok, reason = validate_read_only_cypher(cypher)
        if not ok:
            raise ValueError(reason)
        records = await self._run(cypher)
        columns = list(records[0].keys()) if records else []
        rows: list[list[Any]] = []
        paths: list[Path] = []
        for r in records:
            row = []
            for key in columns:
                value = r[key]
                if _is_path(value):
                    paths.append(_path_from(value))
                    row.append("<path>")
                elif hasattr(value, "labels"):
                    row.append(_node_from(value).to_dict())
                elif hasattr(value, "type") and hasattr(value, "start_node"):
                    row.append(value.type)
                else:
                    row.append(value)
            rows.append(row)
        return columns, rows[:200], paths[:100]

    async def _paths(self, key: str, params: dict[str, Any]) -> GraphResult:
        records = await self._run(CYPHER[key], params)
        return GraphResult(CYPHER[key], [_path_from(r["p"]) for r in records], params)

    async def impacted_customers(self, service, start, end):
        return await self._paths("impacted_customers", {"service": service, "start": start, "end": end})

    async def incidents_for_service(self, service, start, end):
        return await self._paths("incidents_for_service", {"service": service, "start": start, "end": end})

    async def owning_team(self, service):
        return await self._paths("owning_team", {"service": service})

    async def decisions_for_incidents(self, incident_numbers):
        return await self._paths(
            "decisions_for_incidents", {"incidents": [n.upper() for n in incident_numbers]}
        )

    async def decisions_for_service(self, service, start, end):
        return await self._paths("decisions_for_service", {"service": service, "start": start, "end": end})

    async def neighbours_of(self, name):
        return await self._paths("neighbours_of", {"name": name})

    async def path_between(self, a, b):
        return await self._paths("path_between", {"a": a, "b": b})

    async def health(self) -> dict[str, Any]:
        try:
            await self._run("RETURN 1")
            return {"status": "ok", "detail": f"neo4j {settings.neo4j_uri}"}
        except Exception as exc:
            return {"status": "error", "detail": str(exc)[:200]}


def _neo_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (list, dict)):
        return str(value)
    return value


def _node_from(n: Any) -> Node:
    props = dict(n)
    node_id = str(props.get("id") or getattr(n, "element_id", ""))
    label = next(iter(n.labels), "Node") if hasattr(n, "labels") else "Node"
    return Node(id=node_id, label=label, properties=props)


def _edge_from(r: Any, source: str, target: str) -> Edge:
    return Edge(
        id=f"{source}-{r.type}-{target}", source=source, target=target, type=r.type, properties=dict(r)
    )


def _is_path(value: Any) -> bool:
    return hasattr(value, "nodes") and hasattr(value, "relationships")


def _path_from(p: Any) -> Path:
    nodes = [_node_from(n) for n in p.nodes]
    edges = [_edge_from(r, str(r.start_node["id"]), str(r.end_node["id"])) for r in p.relationships]
    return Path(nodes, edges)


_store: GraphStoreService | None = None


def get_graph_store() -> GraphStoreService:
    global _store
    if _store is None:
        _store = Neo4jGraphStore() if settings.graph_store == "neo4j" else InMemoryGraphStore()
        logger.info("graph store: %s", settings.graph_store)
    return _store


def reset_graph_store() -> None:
    global _store
    _store = None
