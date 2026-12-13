"""Research endpoints: start a session (background), inspect it, read events, give feedback."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dashboard import session_summary
from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.repositories import research as repo
from app.schemas import (
    FeedbackRequest,
    Page,
    ResearchRequest,
    ResearchSession,
    ResearchStarted,
    WorkflowEventOut,
)
from app.services import research_service

router = APIRouter(prefix="/research", tags=["research"])


@router.post("", response_model=ResearchStarted, status_code=202)
async def start(
    payload: ResearchRequest, background: BackgroundTasks, user: CurrentUser = Depends(get_current_user)
):
    options = payload.options.model_dump(exclude_none=True) if payload.options else {}
    state = await research_service.create_session(payload.question, user.id, payload.conversation_id, options)
    background.add_task(research_service.start_research, state)
    return ResearchStarted(session_id=state["session_id"], status="running")


@router.get("", response_model=Page)
async def list_sessions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
):
    rows, total = await repo.list_sessions(db, page, page_size)
    return Page(items=[session_summary(r) for r in rows], total=total, page=page, page_size=page_size)


@router.get("/{session_id}", response_model=ResearchSession)
async def get_session(
    session_id: str, db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)
):
    row = await repo.get_session(db, session_id)
    if row is None:
        raise HTTPException(404, "research session not found")
    return row.state


@router.get("/{session_id}/events", response_model=list[WorkflowEventOut])
async def events(
    session_id: str, db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)
):
    if await repo.get_session(db, session_id) is None:
        raise HTTPException(404, "research session not found")
    return await repo.list_events(db, session_id)


@router.post("/{session_id}/feedback")
async def feedback(
    session_id: str,
    payload: FeedbackRequest,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    row = await repo.get_session(db, session_id)
    if row is None:
        raise HTTPException(404, "research session not found")
    row.rating = payload.rating
    row.feedback = payload.comment
    await repo.write_audit(
        db,
        actor=user.email,
        action="research.feedback",
        resource_type="research",
        resource_id=session_id,
        details={"rating": payload.rating},
    )
    await db.commit()
    return {"ok": True}
