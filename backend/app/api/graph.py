"""Knowledge-graph endpoints: overview, node exploration, search, read-only Cypher."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import CurrentUser, get_current_user, require_role
from app.schemas import CypherQueryRequest, CypherQueryResponse, GraphEdge, GraphNode
from rag.graph_store import get_graph_store, validate_read_only_cypher

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get("/overview")
async def overview(limit: int = Query(300, ge=10, le=1000), _: CurrentUser = Depends(get_current_user)):
    nodes, edges, counts = await get_graph_store().overview(limit=limit)
    return {
        "nodes": [GraphNode(**n.to_dict()) for n in nodes],
        "edges": [GraphEdge(**e.to_dict()) for e in edges],
        "counts": counts,
    }


@router.get("/search", response_model=list[GraphNode])
async def search(q: str = Query("", max_length=200), _: CurrentUser = Depends(get_current_user)):
    return [GraphNode(**n.to_dict()) for n in await get_graph_store().search(q)]


@router.get("/node/{node_id}")
async def node(node_id: str, _: CurrentUser = Depends(get_current_user)):
    found, neighbours, edges = await get_graph_store().node(node_id)
    if found is None:
        raise HTTPException(404, "node not found")
    return {
        "node": GraphNode(**found.to_dict()),
        "neighbours": [GraphNode(**n.to_dict()) for n in neighbours],
        "edges": [GraphEdge(**e.to_dict()) for e in edges],
    }


@router.post("/query", response_model=CypherQueryResponse)
async def query(payload: CypherQueryRequest, _: CurrentUser = Depends(require_role("analyst"))):
    ok, reason = validate_read_only_cypher(payload.cypher)
    if not ok:
        raise HTTPException(400, f"rejected: {reason}")
    try:
        columns, rows, paths = await get_graph_store().run_read_query(payload.cypher)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - Neo4j syntax errors etc.
        raise HTTPException(400, f"query failed: {str(exc)[:200]}") from exc
    return CypherQueryResponse(columns=columns, rows=rows, paths=[p.to_dict() for p in paths])
