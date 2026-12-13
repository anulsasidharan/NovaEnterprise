"""Agents, approvals, audit, settings, memory and MCP introspection endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from agents.graph import graph_description
from agents.specialists import ALL_AGENTS
from app.api.dashboard import session_summary
from app.core.config import settings
from app.core.database import get_db
from app.core.llm import llm_info
from app.core.redis import redis_kind
from app.core.security import CurrentUser, get_current_user, require_role
from app.repositories import research as repo
from app.schemas import AgentInfo, AgentsResponse, ApprovalDecision, ApprovalRequestOut, AuditPage, MemoryItem
from app.services import approval_service
from app.tools import TOOL_POLICIES, registry
from memory.short_term import short_term_memory
from memory.user_memory import user_memory

router = APIRouter(tags=["misc"])

AGENT_NODES = {
    "research_supervisor": ["analyze_query", "assess_complexity", "route_retrieval"],
    "research_agent": ["decompose"],
    "document_agent": ["vector_retrieval"],
    "vector_retrieval_agent": ["vector_retrieval", "corrective_retrieval"],
    "sql_agent": ["sql_retrieval"],
    "graph_agent": ["graph_retrieval"],
    "evidence_verification_agent": ["verify_evidence", "check_missing_evidence"],
    "answer_synthesis_agent": ["synthesize_answer", "verify_citations"],
}


@router.get("/agents", response_model=AgentsResponse)
async def agents(db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)):
    stats = await repo.node_stats(db)
    infos = []
    for cls in ALL_AGENTS:
        nodes = AGENT_NODES.get(cls.name, [])
        runs = sum(stats.get(n, {}).get("runs", 0) for n in nodes)
        avgs = [stats[n]["avg_duration_ms"] for n in nodes if n in stats]
        last = [stats[n]["last_run_at"] for n in nodes if n in stats and stats[n]["last_run_at"]]
        infos.append(
            AgentInfo(
                name=cls.name,
                role=cls.role,
                description=cls.description,
                tools=list(cls.tools),
                runs=runs,
                avg_duration_ms=round(sum(avgs) / len(avgs), 1) if avgs else 0.0,
                last_run_at=max(last) if last else None,
            )
        )
    run_stats = await repo.session_stats(db)
    return AgentsResponse(
        agents=infos,
        graph=graph_description(),
        recent_runs=[session_summary(r) for r in await repo.recent_sessions(db, 10)],
        stats=run_stats,
    )


@router.get("/approvals", response_model=list[ApprovalRequestOut])
async def list_approvals(
    status: str | None = None, db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)
):
    return [approval_service.approval_dict(a) for a in await repo.list_approvals(db, status)]


@router.get("/approvals/{approval_id}", response_model=ApprovalRequestOut)
async def get_approval(
    approval_id: str, db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)
):
    row = await repo.get_approval(db, approval_id)
    if row is None:
        raise HTTPException(404, "approval request not found")
    return approval_service.approval_dict(row)


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalRequestOut)
async def approve(
    approval_id: str,
    payload: ApprovalDecision,
    request: Request,
    user: CurrentUser = Depends(require_role("admin")),
):
    return await approval_service.decide(
        approval_id, True, user, payload.note, request.headers.get("X-Request-ID")
    )


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalRequestOut)
async def reject(
    approval_id: str,
    payload: ApprovalDecision,
    request: Request,
    user: CurrentUser = Depends(require_role("admin")),
):
    return await approval_service.decide(
        approval_id, False, user, payload.note, request.headers.get("X-Request-ID")
    )


@router.get("/audit", response_model=AuditPage)
async def audit(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    actor: str = "",
    action: str = "",
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(require_role("analyst")),
):
    rows, total = await repo.list_audit(db, page, page_size, actor, action)
    return AuditPage(items=rows, total=total)


@router.get("/settings")
async def get_settings_view(_: CurrentUser = Depends(get_current_user)):
    return {
        "demo_mode": settings.demo_mode,
        "environment": settings.environment,
        "llm": llm_info(),
        "vector_store": settings.vector_store,
        "graph_store": settings.graph_store,
        "redis": redis_kind(),
        "database": "sqlite" if settings.is_sqlite else "postgres",
        "retrieval": {
            "hybrid_alpha": settings.hybrid_alpha,
            "rerank_enabled": settings.rerank_enabled,
            "max_subquestions": settings.max_subquestions,
            "max_corrective_rounds": settings.max_corrective_rounds,
            "sql_row_limit": settings.sql_row_limit,
        },
        "approval_required_tools": [n for n, p in TOOL_POLICIES.items() if p.requires_approval],
    }


@router.get("/mcp/tools")
async def mcp_tools(_: CurrentUser = Depends(get_current_user)):
    return {"tools": registry.describe()}


@router.get("/memory/me")
async def my_memory(db: AsyncSession = Depends(get_db), user: CurrentUser = Depends(get_current_user)):
    rows = await user_memory.list(db, user.id, limit=50)
    items = [
        MemoryItem(
            id=r.id,
            scope="user" if r.scope == "user" else "research",
            content=r.content,
            created_at=r.created_at,
            metadata=r.meta or {},
        )
        for r in rows
    ]
    session = await short_term_memory.get_session(user.id) or {}
    return {"user_memory": items, "recent_conversations": session.get("recent_conversations", [])}


@router.delete("/memory/me")
async def clear_my_memory(db: AsyncSession = Depends(get_db), user: CurrentUser = Depends(get_current_user)):
    deleted = await user_memory.clear(db, user.id)
    await repo.write_audit(
        db,
        actor=user.email,
        action="memory.clear",
        resource_type="user_memory",
        resource_id=user.id,
        details={"deleted": deleted},
    )
    await db.commit()
    return {"deleted": deleted}
