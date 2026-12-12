"""
Approval service — Phase 12 (P12-2).

Implements the approval gate for destructive actions (CLAUDE.md invariant 10).
Only action currently gated: delete_document.

Flow:
  1. create_request(action, resource_id, requested_by) → request_id
  2. decide(request_id, decision, decided_by)          → updated request
  3. The caller executes the action only if decision == "approved"

Storage: in-memory dict (offline mode).
Production path: replace with DB table + audit log.
"""
from __future__ import annotations

import uuid
import logging
from datetime import datetime, timezone
from enum import Enum
from functools import lru_cache
from typing import Any

logger = logging.getLogger(__name__)


class ApprovalAction(str, Enum):
    delete_document = "delete_document"


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


class ApprovalService:
    """In-memory approval gate service."""

    def __init__(self) -> None:
        self._requests: dict[str, dict[str, Any]] = {}

    def create_request(
        self,
        action: ApprovalAction,
        resource_id: str,
        requested_by: str,
        payload: dict[str, Any] | None = None,
    ) -> str:
        request_id = str(uuid.uuid4())
        self._requests[request_id] = {
            "id": request_id,
            "action": action.value,
            "resource_id": resource_id,
            "requested_by": requested_by,
            "payload": payload or {},
            "status": "pending",
            "created_at": _now().isoformat(),
            "decided_at": None,
            "decided_by": None,
        }
        logger.info(
            "Approval request %s created: %s on %s by %s",
            request_id, action.value, resource_id, requested_by,
        )
        return request_id

    def decide(
        self,
        request_id: str,
        decision: str,
        decided_by: str,
    ) -> dict[str, Any] | None:
        """Approve or reject a pending request. Returns updated request or None."""
        req = self._requests.get(request_id)
        if req is None:
            logger.warning("Approval request %s not found", request_id)
            return None
        if req["status"] != "pending":
            logger.warning("Approval request %s already decided: %s", request_id, req["status"])
            return req
        req["status"] = decision  # "approved" or "rejected"
        req["decided_at"] = _now().isoformat()
        req["decided_by"] = decided_by
        logger.info("Approval request %s %s by %s", request_id, decision, decided_by)
        return req

    def get_request(self, request_id: str) -> dict[str, Any] | None:
        return self._requests.get(request_id)

    def get_requests_for_resource(self, resource_id: str) -> list[dict[str, Any]]:
        return [r for r in self._requests.values() if r["resource_id"] == resource_id]

    def list_pending(self) -> list[dict[str, Any]]:
        return [r for r in self._requests.values() if r["status"] == "pending"]


@lru_cache(maxsize=1)
def get_approval_service() -> ApprovalService:
    return ApprovalService()
