"""
Pydantic response schemas for Browse API endpoints (Phase 4).

Covers: customers, incidents, decisions, graph entities.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


# ── Customers ────────────────────────────────────────────────────────────────

class CustomerOut(BaseModel):
    id: str
    name: str
    tier: str            # enterprise | mid-market | smb
    industry: str
    contact_email: str


class CustomerListOut(BaseModel):
    items: list[CustomerOut]
    total: int


# ── Incidents ────────────────────────────────────────────────────────────────

class IncidentOut(BaseModel):
    id: str
    title: str
    service: str
    severity: str                             # P1 | P2 | P3
    status: str                               # open | resolved
    started_at: datetime
    resolved_at: Optional[datetime] = None
    impacted_customers: list[str] = []


class IncidentListOut(BaseModel):
    items: list[IncidentOut]
    total: int


# ── Decisions ────────────────────────────────────────────────────────────────

class DecisionOut(BaseModel):
    id: str
    title: str
    decision_type: str   # adr | postmortem | policy
    service: str
    created_at: datetime
    summary: str


class DecisionListOut(BaseModel):
    items: list[DecisionOut]
    total: int


# ── Graph entities ───────────────────────────────────────────────────────────

class GraphEntityOut(BaseModel):
    id: str
    label: str           # Service | Team | Customer | Incident | Employee | Decision
    name: str
    properties: dict[str, Any] = {}
    neighbor_count: int = 0


class GraphEntityDetail(GraphEntityOut):
    neighbors: list[GraphEntityOut] = []


class GraphEntityListOut(BaseModel):
    items: list[GraphEntityOut]
    total: int
