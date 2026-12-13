"""Graph Agent: answers relationship questions by traversing Neo4j (or the in-memory graph).

TEACHING POINT: the agent does not write free-form Cypher. It picks a typed
traversal (impacted customers, owning team, decisions addressing incidents...)
based on the sub-question. The store returns the exact Cypher that was run so
students can copy it into Neo4j Browser.
"""

from __future__ import annotations

import time
from typing import Any

from agents import rules
from rag.graph_store import GraphResult, get_graph_store


class GraphAgent:
    name = "graph_agent"
    role = "Relationship traversal"
    description = "Runs typed Cypher traversals over the enterprise knowledge graph (customers, services, teams, incidents, decisions)."
    tools = ["graph_traverse"]

    @staticmethod
    def choose_traversal(text: str) -> str:
        t = text.lower()
        if "decision" in t or "prevent" in t or "recurrence" in t or "adr" in t:
            return "decisions_for_service"
        if "own" in t or "responsible" in t or "team" in t:
            return "owning_team"
        if "impact" in t or "affected" in t or "which customers" in t:
            return "impacted_customers"
        if "incident" in t:
            return "incidents_for_service"
        return "neighbours_of"

    async def run(
        self, subquestion: dict[str, Any], analysis: dict[str, Any], time_range: dict[str, str] | None
    ) -> tuple[str, GraphResult, int]:
        store = get_graph_store()
        service = rules.primary_service(analysis)
        start = (time_range or {}).get("start")
        end = (time_range or {}).get("end")
        traversal = self.choose_traversal(subquestion["text"])
        started = time.perf_counter()
        if traversal == "decisions_for_service" and service:
            result = await store.decisions_for_service(service, start, end)
        elif traversal == "owning_team" and service:
            result = await store.owning_team(service)
        elif traversal == "impacted_customers" and service:
            result = await store.impacted_customers(service, start, end)
        elif traversal == "incidents_for_service" and service:
            result = await store.incidents_for_service(service, start, end)
        else:
            entity = next((e["name"] for e in analysis.get("entities") or []), None)
            result = await store.neighbours_of(entity or service or subquestion["text"][:40])
            traversal = "neighbours_of"
        return traversal, result, int((time.perf_counter() - started) * 1000)

    @staticmethod
    def to_evidence(subquestion_id: str, traversal: str, result: GraphResult) -> list[dict[str, Any]]:
        if not result.paths:
            return []
        chains = []
        for p in result.paths[:8]:
            chains.append(" -> ".join(f"{n.label}({_name(n)})" for n in p.nodes))
        first = result.paths[0].nodes[-1]
        return [
            {
                "id": f"graph:{subquestion_id}:{traversal}",
                "source_type": "graph",
                "title": f"Graph traversal: {traversal.replace('_', ' ')} ({len(result.paths)} paths)",
                "snippet": "; ".join(chains)[:600],
                "score": 1.0,
                "metadata": {
                    "locator": f"graph:{first.label}({_name(first)})",
                    "traversal": traversal,
                    "path_count": len(result.paths),
                    "subquestion_id": subquestion_id,
                    "nodes": sorted({_name(n) for p in result.paths for n in p.nodes}),
                },
            }
        ]


def _name(node: Any) -> str:
    p = node.properties
    return str(
        p.get("name") or p.get("incident_number") or p.get("decision_number") or p.get("title") or node.id
    )
