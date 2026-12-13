"""Dashboard summary endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.repositories import documents as doc_repo
from app.repositories import domain as domain_repo
from app.repositories import research as repo
from app.schemas import DashboardSummary
from rag.graph_store import get_graph_store

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def session_summary(row) -> dict:
    return {
        "id": row.id,
        "question": row.question,
        "status": row.status,
        "complexity": row.complexity,
        "strategies_used": row.strategies_used or [],
        "confidence": row.confidence,
        "created_at": row.created_at,
        "finished_at": row.finished_at,
        "duration_ms": row.duration_ms,
    }


@router.get("/summary", response_model=DashboardSummary)
async def summary(db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)):
    docs, chunks = await doc_repo.counts(db)
    nodes, edges, _counts = await get_graph_store().overview(limit=1000)
    stats = await repo.session_stats(db)
    return DashboardSummary(
        documents_indexed=docs,
        chunks_indexed=chunks,
        graph_nodes=len(nodes),
        graph_edges=len(edges),
        research_sessions_total=stats["runs_total"],
        research_sessions_today=stats["runs_today"],
        open_incidents=await domain_repo.open_incident_count(db),
        avg_research_seconds=round(stats["avg_duration_ms"] / 1000, 2),
        recent_sessions=[session_summary(r) for r in await repo.recent_sessions(db, 8)],
        strategy_usage=stats["strategy_usage"],
        recent_events=await repo.recent_events(db, 15),
    )
