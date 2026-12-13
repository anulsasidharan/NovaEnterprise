"""LangChain tools wrapping the retrieval layer (also exposed over MCP)."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from app.tools.policy import registry
from rag.graph_store import get_graph_store
from rag.retriever import retrieve
from rag.sql_retrieval import run_read_only


@tool
async def search_documents(query: str, top_k: int = 5, mode: str = "hybrid") -> dict[str, Any]:
    """Search NovaEnterprise documents (policies, postmortems, ADRs, meeting notes). Returns cited chunks."""
    evidence, info = await retrieve(query, top_k=top_k, mode=mode)
    return {"results": [e.model_dump() for e in evidence], **info}


@tool
async def run_sql_readonly(sql: str) -> dict[str, Any]:
    """Run ONE validated read-only SELECT over the allowlisted enterprise schema."""
    result = await run_read_only(sql)
    return {"sql": result.sql, "rows": result.rows, "row_count": result.row_count, "error": result.error}


@tool
async def graph_neighbours(name: str) -> dict[str, Any]:
    """Return the direct relationships of a customer, service, team, incident, decision or project."""
    result = await get_graph_store().neighbours_of(name)
    return {"cypher": result.cypher, "paths": [p.to_dict() for p in result.paths]}


@tool
async def graph_traverse(
    traversal: str, service: str, start: str | None = None, end: str | None = None
) -> dict[str, Any]:
    """Typed traversal: impacted_customers | incidents_for_service | owning_team | decisions_for_service."""
    store = get_graph_store()
    fn = {
        "impacted_customers": lambda: store.impacted_customers(service, start, end),
        "incidents_for_service": lambda: store.incidents_for_service(service, start, end),
        "owning_team": lambda: store.owning_team(service),
        "decisions_for_service": lambda: store.decisions_for_service(service, start, end),
    }.get(traversal)
    if fn is None:
        return {"error": f"unknown traversal {traversal}"}
    result = await fn()
    return {"cypher": result.cypher, "paths": [p.to_dict() for p in result.paths]}


ALL_TOOLS = [search_documents, run_sql_readonly, graph_neighbours, graph_traverse]
for _t in ALL_TOOLS:
    registry.register(_t)
