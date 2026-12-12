"""
Pydantic schemas for Research Session API (Phase 4).

The full workflow payload (Evidence, ResearchState) is added in Phase 5 / Phase 11.
These schemas define the HTTP contract for session creation, status polling, and events.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class ResearchSessionCreate(BaseModel):
    question: str = Field(..., min_length=5, max_length=2000)


class ResearchSessionOut(BaseModel):
    id: str
    question: str
    status: str                           # pending | running | completed | failed
    created_at: datetime
    completed_at: Optional[datetime] = None
    answer: Optional[str] = None
    strategies_used: list[str] = []
    evidence_count: int = 0
    sub_question_count: int = 0
    corrective_rounds: int = 0
    verification_ratio: Optional[float] = None


class ResearchSessionListOut(BaseModel):
    items: list[ResearchSessionOut]
    total: int


class ResearchSessionCreated(BaseModel):
    session_id: str
    status: str
    message: str


class WorkflowEventOut(BaseModel):
    id: str
    session_id: str
    node_name: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    payload: dict[str, Any] = {}
    error: Optional[str] = None


class WorkflowEventsOut(BaseModel):
    session_id: str
    events: list[WorkflowEventOut]
    total: int
