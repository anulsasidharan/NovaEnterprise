"""Research sessions, events, approvals and audit data access."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ApprovalRequest, AuditLog, ResearchQuery, ResearchSession, WorkflowEvent
from app.models.entities import utcnow

# ---------------- sessions ----------------


async def create_session(
    db: AsyncSession,
    *,
    session_id: str,
    user_id: str,
    question: str,
    conversation_id: str | None,
    state: dict,
) -> ResearchSession:
    row = ResearchSession(
        id=session_id, user_id=user_id, question=question, conversation_id=conversation_id, state=state
    )
    db.add(row)
    await db.flush()
    return row


async def get_session(db: AsyncSession, session_id: str) -> ResearchSession | None:
    return await db.get(ResearchSession, session_id)


async def save_session_state(db: AsyncSession, session_id: str, state: dict[str, Any]) -> None:
    row = await db.get(ResearchSession, session_id)
    if row is None:
        return
    row.state = state
    row.status = state.get("status", row.status)
    row.complexity = state.get("complexity")
    row.strategies_used = list(state.get("strategies_used") or [])
    row.current_node = state.get("current_node")
    answer = state.get("answer") or {}
    row.answer_text = answer.get("text")
    row.confidence = answer.get("confidence")
    if state.get("finished_at"):
        row.finished_at = _parse_dt(state["finished_at"])
        row.duration_ms = state.get("duration_ms")


async def list_sessions(
    db: AsyncSession, page: int = 1, page_size: int = 20, user_id: str | None = None
) -> tuple[list[ResearchSession], int]:
    stmt = select(ResearchSession)
    if user_id:
        stmt = stmt.where(ResearchSession.user_id == user_id)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = await db.execute(
        stmt.order_by(ResearchSession.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    return list(rows.scalars()), total


async def recent_sessions(db: AsyncSession, limit: int = 10) -> list[ResearchSession]:
    res = await db.execute(select(ResearchSession).order_by(ResearchSession.created_at.desc()).limit(limit))
    return list(res.scalars())


async def completed_sessions(db: AsyncSession, limit: int = 200) -> list[ResearchSession]:
    res = await db.execute(
        select(ResearchSession)
        .where(ResearchSession.status == "completed")
        .order_by(ResearchSession.created_at.desc())
        .limit(limit)
    )
    return list(res.scalars())


async def session_stats(db: AsyncSession) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(
                ResearchSession.status,
                ResearchSession.duration_ms,
                ResearchSession.state,
                ResearchSession.strategies_used,
                ResearchSession.created_at,
            )
        )
    ).all()
    total = len(rows)
    completed = sum(1 for s, *_ in rows if s == "completed")
    failed = sum(1 for s, *_ in rows if s == "failed")
    durations = [d for _, d, *_ in rows if d]
    tokens = sum(int((st or {}).get("token_usage", {}).get("total_tokens", 0)) for _, _, st, *_ in rows)
    cost = sum(
        float((st or {}).get("token_usage", {}).get("estimated_cost_usd", 0.0)) for _, _, st, *_ in rows
    )
    usage = {"vector": 0, "sql": 0, "graph": 0, "hybrid": 0}
    for _, _, _, strategies, _ in rows:
        for s in strategies or []:
            if s in usage:
                usage[s] += 1
    today = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
    today_count = sum(1 for *_, created in rows if created and created >= today)
    return {
        "runs_total": total,
        "runs_completed": completed,
        "runs_failed": failed,
        "runs_today": today_count,
        "avg_duration_ms": round(sum(durations) / len(durations), 1) if durations else 0.0,
        "total_tokens": tokens,
        "total_estimated_cost_usd": round(cost, 6),
        "strategy_usage": usage,
    }


# ---------------- queries / events ----------------


async def record_query(
    db: AsyncSession,
    *,
    session_id: str,
    subquestion_id: str | None,
    strategy: str,
    query_text: str,
    result_count: int,
    duration_ms: int,
    error: str | None = None,
) -> None:
    db.add(
        ResearchQuery(
            session_id=session_id,
            subquestion_id=subquestion_id,
            strategy=strategy,
            query_text=query_text[:4000],
            result_count=result_count,
            duration_ms=duration_ms,
            error=error,
        )
    )


async def list_events(db: AsyncSession, session_id: str, limit: int = 300) -> list[WorkflowEvent]:
    res = await db.execute(
        select(WorkflowEvent)
        .where(WorkflowEvent.session_id == session_id)
        .order_by(WorkflowEvent.created_at.asc(), WorkflowEvent.id)
        .limit(limit)
    )
    return list(res.scalars())


async def recent_events(db: AsyncSession, limit: int = 20) -> list[WorkflowEvent]:
    res = await db.execute(select(WorkflowEvent).order_by(WorkflowEvent.created_at.desc()).limit(limit))
    return list(res.scalars())


async def node_stats(db: AsyncSession) -> dict[str, dict[str, Any]]:
    rows = (
        await db.execute(
            select(
                WorkflowEvent.node,
                func.count(WorkflowEvent.id),
                func.avg(WorkflowEvent.duration_ms),
                func.max(WorkflowEvent.created_at),
            )
            .where(WorkflowEvent.event_type == "node_completed")
            .group_by(WorkflowEvent.node)
        )
    ).all()
    return {
        node: {"runs": count, "avg_duration_ms": float(avg or 0), "last_run_at": last}
        for node, count, avg, last in rows
    }


# ---------------- approvals ----------------


async def create_approval(
    db: AsyncSession, *, action: str, payload: dict, reason: str, requested_by: str
) -> ApprovalRequest:
    req = ApprovalRequest(action=action, payload=payload, reason=reason, requested_by=requested_by)
    db.add(req)
    await db.flush()
    return req


async def get_approval(db: AsyncSession, approval_id: str) -> ApprovalRequest | None:
    return await db.get(ApprovalRequest, approval_id)


async def list_approvals(db: AsyncSession, status: str | None = None) -> list[ApprovalRequest]:
    stmt = select(ApprovalRequest)
    if status:
        stmt = stmt.where(ApprovalRequest.status == status)
    res = await db.execute(stmt.order_by(ApprovalRequest.created_at.desc()))
    return list(res.scalars())


async def decide_approval(
    db: AsyncSession, req: ApprovalRequest, status: str, decided_by: str, note: str | None
):
    req.status = status
    req.decided_by = decided_by
    req.decision_note = note
    req.decided_at = utcnow()


# ---------------- audit ----------------


async def write_audit(
    db: AsyncSession,
    *,
    actor: str,
    action: str,
    actor_type: str = "user",
    resource_type: str = "",
    resource_id: str | None = None,
    details: dict | None = None,
    request_id: str | None = None,
) -> AuditLog:
    row = AuditLog(
        actor=actor,
        actor_type=actor_type,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
        request_id=request_id,
    )
    db.add(row)
    await db.flush()
    return row


async def list_audit(db: AsyncSession, page: int = 1, page_size: int = 50, actor: str = "", action: str = ""):
    stmt = select(AuditLog)
    if actor:
        stmt = stmt.where(AuditLog.actor.like(f"%{actor}%"))
    if action:
        stmt = stmt.where(AuditLog.action.like(f"%{action}%"))
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = await db.execute(
        stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    return list(rows.scalars()), total


def _parse_dt(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value)).replace(tzinfo=None)
    except Exception:
        return None
