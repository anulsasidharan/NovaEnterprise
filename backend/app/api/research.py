"""
Research Session API — Phase 11 (P11-4).

Replaces the Phase 4 in-memory stub (_sessions dict) with the real
LangGraph workflow via ResearchService.

The HTTP contract is UNCHANGED from Phase 4:
  POST /api/v1/research          → 202  {session_id, status:"pending"}
  GET  /api/v1/research          → list sessions
  GET  /api/v1/research/{id}     → session status + answer (when complete)
  GET  /api/v1/research/{id}/events → ordered workflow node events

The 202-and-poll contract:
  1. POST returns 202 immediately.
  2. A FastAPI BackgroundTask runs run_workflow() after the response is sent.
  3. The client polls GET /{id} every 2 s until status == "completed" | "failed".
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from ..core.security import TokenData, require_role
from ..schemas.research import (
    ResearchSessionCreate,
    ResearchSessionCreated,
    ResearchSessionListOut,
    ResearchSessionOut,
    WorkflowEventsOut,
)
from ..services.research_service import get_research_service

router = APIRouter(prefix="/api/v1/research", tags=["research"])


@router.post(
    "",
    status_code=202,
    response_model=ResearchSessionCreated,
    summary="Start a research session (analyst+)",
)
async def create_research_session(
    body: ResearchSessionCreate,
    background_tasks: BackgroundTasks,
    user: Annotated[TokenData, Depends(require_role("analyst", "admin"))],
):
    svc = get_research_service()
    session_id = svc.create_session(body.question, user_id=user.sub)
    # Schedule the workflow — this runs AFTER the 202 is sent to the client
    background_tasks.add_task(svc.run_workflow, session_id, body.question)
    return ResearchSessionCreated(
        session_id=session_id,
        status="pending",
        message=(
            f"Research session created. "
            f"Poll GET /api/v1/research/{session_id} for progress."
        ),
    )


@router.get("", response_model=ResearchSessionListOut, summary="List research sessions")
async def list_research_sessions(
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    svc = get_research_service()
    items, total = svc.list_sessions(skip=skip, limit=limit)
    return ResearchSessionListOut(items=items, total=total)


@router.get(
    "/{session_id}",
    response_model=ResearchSessionOut,
    summary="Get research session status",
)
async def get_research_session(
    session_id: str,
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
):
    session = get_research_service().get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.get(
    "/{session_id}/events",
    response_model=WorkflowEventsOut,
    summary="Get workflow node execution events",
)
async def get_session_events(
    session_id: str,
    _user: Annotated[TokenData, Depends(require_role("viewer", "analyst", "admin"))],
):
    svc = get_research_service()
    if not svc.get_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    evts = svc.get_events(session_id)
    return WorkflowEventsOut(session_id=session_id, events=evts, total=len(evts))
