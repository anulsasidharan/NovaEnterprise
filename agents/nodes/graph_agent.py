"""
Graph specialist agent — Phase 9 (P9-3).

GraphAgent executes typed Cypher traversals against the in-memory graph store.

CLAUDE.md invariant 2: graph access goes through TYPED TRAVERSALS only.
  Free-form LLM-generated Cypher is NEVER executed.  Each traversal is a
  named Python method on GraphStoreService with fixed parameters.

The agent maps sub-question text → traversal name using keyword rules,
then calls the appropriate typed method and returns Evidence objects
with source_type="graph".

Traversal mapping (from rag/graph_store.py):
  get_service_customers(service_name)   → customers impacted via incidents
  get_service_owners(service_name)      → teams that own a service
  get_service_incidents(service_name)   → incidents affecting a service
  get_related_decisions(service_name)   → ADRs/postmortems linked to service
"""
from __future__ import annotations

import logging
import re
from typing import Any

from rag.graph_store import get_graph_store

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Known service entity extraction
# ---------------------------------------------------------------------------

_SERVICE_NAMES: list[str] = [
    "Payments API",
    "Identity Service",
    "Data Pipeline",
    "Analytics Dashboard",
    "Notification Service",
    "Billing Engine",
    "Customer Portal",
    "Search Service",
]

_SERVICE_PATTERNS: dict[str, re.Pattern[str]] = {
    name: re.compile(re.escape(name), re.IGNORECASE) for name in _SERVICE_NAMES
}

_DEFAULT_SERVICE = "Payments API"


def _extract_service(text: str) -> str:
    for name, pat in _SERVICE_PATTERNS.items():
        if pat.search(text):
            return name
    return _DEFAULT_SERVICE


# ---------------------------------------------------------------------------
# Traversal selection
# ---------------------------------------------------------------------------

_CUSTOMER_KEYWORDS = re.compile(
    r"\b(customer|client|user|impacted|affected)\b", re.IGNORECASE
)
_OWNER_KEYWORDS = re.compile(
    r"\b(team|own|responsible|managed?\s+by)\b", re.IGNORECASE
)
_INCIDENT_KEYWORDS = re.compile(
    r"\b(incident|outage|failure|issue|event)\b", re.IGNORECASE
)
_DECISION_KEYWORDS = re.compile(
    r"\b(decision|adr|postmortem|prevent|recurrence|lesson|action)\b", re.IGNORECASE
)


def _select_traversal(text: str) -> str:
    """
    Map a sub-question text to a traversal method name using keyword priority.

    Priority (first match wins):
    1. Customer/impact keywords → get_service_customers
    2. Team/owner keywords      → get_service_owners
    3. Incident keywords        → get_service_incidents
    4. Decision/ADR keywords    → get_related_decisions
    5. Default                  → get_service_incidents
    """
    if _CUSTOMER_KEYWORDS.search(text):
        return "get_service_customers"
    if _OWNER_KEYWORDS.search(text):
        return "get_service_owners"
    if _INCIDENT_KEYWORDS.search(text):
        return "get_service_incidents"
    if _DECISION_KEYWORDS.search(text):
        return "get_related_decisions"
    return "get_service_incidents"


# ---------------------------------------------------------------------------
# GraphAgent
# ---------------------------------------------------------------------------

class GraphAgent:
    """
    Specialist agent for graph traversal retrieval.

    Uses typed traversals only — never free-form Cypher.
    """

    def __init__(self) -> None:
        self._graph = get_graph_store()

    def run(self, sub_question: str) -> tuple[list[dict[str, Any]], str]:
        """
        Execute the appropriate typed traversal for *sub_question*.

        Returns (evidence_dicts, cypher_string).
        The cypher_string is the equivalent Cypher produced by the traversal
        method and is included in evidence metadata for transparency.
        """
        service = _extract_service(sub_question)
        traversal = _select_traversal(sub_question)

        try:
            method = getattr(self._graph, traversal)
            evidence_list, cypher = method(service)
            logger.debug(
                "GraphAgent traversal=%s service=%s returned %d items",
                traversal,
                service,
                len(evidence_list),
            )
            dicts = [
                {**e.model_dump(), "metadata": {**e.metadata, "cypher": cypher}}
                for e in evidence_list
            ]
            return dicts, cypher
        except Exception:
            logger.exception(
                "GraphAgent traversal %s failed for service %s", traversal, service
            )
            return [], ""


def run_graph_agent(sub_question: str) -> tuple[list[dict[str, Any]], str]:
    """Convenience function used by workflow nodes."""
    return GraphAgent().run(sub_question)
