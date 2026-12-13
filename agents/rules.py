"""Deterministic rules that back up (or replace, offline) the LLM decisions.

TEACHING POINT: production agents combine model judgement with explicit
rules. Rules make the demo reproducible with the fake provider and act as
guard-rails when a real model is configured.
"""

from __future__ import annotations

import re
from typing import Any

from rag.entity_extraction import EntityDictionary, extract_entities
from rag.time_ranges import detect_time_phrase

RELATIONSHIP_WORDS = (
    "impact",
    "affected",
    "own",
    "owner",
    "responsible",
    "address",
    "prevent",
    "recurrence",
    "depend",
    "member",
    "relat",
    "connected",
)
ANAPHORA = ("those", "these", "them", "it", "they", "that", "such")
AGGREGATION_WORDS = ("how many", "count", "number of", "total", "average", "sum", "most", "least")
CLAUSE_SPLIT = re.compile(
    r",\s*(?=(?:and\s+)?(?:which|what|who|how|when|where)\b)|\band\s+(?=(?:which|what|who|how)\b)", re.I
)


def analyze_question(question: str, dictionary: EntityDictionary) -> dict[str, Any]:
    lowered = question.lower()
    entities = [{"name": e.name, "type": e.type} for e in extract_entities(question, dictionary)]
    return {
        "intent": question.strip().rstrip("?")[:200],
        "entities": entities,
        "time_range": detect_time_phrase(question),
        "requires_relationships": any(w in lowered for w in RELATIONSHIP_WORDS),
        "requires_aggregation": any(w in lowered for w in AGGREGATION_WORDS),
    }


def split_clauses(question: str) -> list[str]:
    parts = [p.strip(" ,?") for p in CLAUSE_SPLIT.split(question) if p and p.strip(" ,?")]
    return parts or [question.strip(" ?")]


def assess_complexity(question: str, analysis: dict[str, Any]) -> tuple[str, str]:
    clauses = split_clauses(question)
    entity_count = len(analysis.get("entities") or [])
    if len(clauses) >= 3 or (len(clauses) >= 2 and analysis.get("requires_relationships")):
        return "complex", f"{len(clauses)} sub-questions spanning documents, records and relationships"
    if len(clauses) == 2 or analysis.get("requires_relationships") or entity_count > 1:
        return "moderate", "two sources or a relationship lookup are needed"
    return "simple", "one fact from one source"


def strategy_for(clause: str, analysis: dict[str, Any] | None = None) -> str:
    """Rule-based routing used offline and as a sanity check on the LLM's choice."""
    c = clause.lower()
    if any(w in c for w in ("decision", "prevent", "recurrence", "adr", "why", "root cause", "lesson")):
        return "hybrid"
    if any(
        w in c
        for w in ("impacted", "affected", "own", "owner", "responsible", "team", "member of", "depends")
    ):
        return "graph"
    if any(
        w in c
        for w in (
            "how many",
            "count",
            "list",
            "incidents occurred",
            "what incidents",
            "which incidents",
            "severity",
            "when",
        )
    ):
        return "sql"
    if any(
        w in c for w in ("policy", "runbook", "meeting", "document", "say", "describe", "summar", "explain")
    ):
        return "vector"
    return "vector"


def decompose(question: str, analysis: dict[str, Any], max_subquestions: int = 4) -> list[dict[str, Any]]:
    """Deterministic decomposition: split on question clauses, carry the shared subject into each clause."""
    clauses = split_clauses(question)[:max_subquestions]
    subject_entities = [
        e["name"]
        for e in analysis.get("entities") or []
        if e["type"] in ("Service", "Customer", "Team", "Project")
    ]
    time_phrase = analysis.get("time_range")
    subquestions = []
    for idx, clause in enumerate(clauses):
        text = clause[0].upper() + clause[1:]
        # make later clauses self-contained ("what incidents occurred" -> "... for Payments API last quarter"),
        # but only when the clause has no subject of its own (short, or refers back with "those/these/it").
        needs_subject = idx > 0 and (
            len(clause.split()) <= 8 or any(w in clause.lower().split() for w in ANAPHORA)
        )
        if needs_subject and subject_entities and subject_entities[0].lower() not in text.lower():
            text = f"{text} for {subject_entities[0]}"
        if needs_subject and time_phrase and time_phrase not in text.lower():
            text = f"{text} {time_phrase}"
        subquestions.append(
            {
                "id": f"sq{idx + 1}",
                "text": text.rstrip("?") + "?",
                "strategy": strategy_for(clause, analysis),
                "status": "pending",
                "depends_on": [f"sq{idx}"] if idx else [],
            }
        )
    return subquestions


def plan_from_subquestions(subquestions: list[dict[str, Any]]) -> dict[str, Any]:
    reasons = {
        "vector": "narrative evidence lives in documents",
        "sql": "structured records answer this precisely",
        "graph": "this is a relationship traversal",
        "hybrid": "needs both documents and relationships",
        "keyword": "exact identifiers are best found by keyword search",
    }
    return {
        "steps": [
            {
                "subquestion_id": sq["id"],
                "strategy": sq["strategy"],
                "reason": reasons.get(sq["strategy"], ""),
            }
            for sq in subquestions
        ]
    }


def retrieval_queue(plan: dict[str, Any], allowed: list[str] | None = None) -> list[str]:
    """Which retrieval nodes must run, in a fixed teaching order."""
    wanted: set[str] = set()
    for step in plan.get("steps", []):
        s = step["strategy"]
        if s in ("vector", "keyword"):
            wanted.add("vector_retrieval")
        elif s == "sql":
            wanted.add("sql_retrieval")
        elif s == "graph":
            wanted.add("graph_retrieval")
        elif s == "hybrid":
            wanted.update({"vector_retrieval", "graph_retrieval"})
    if allowed:
        mapping = {
            "vector": "vector_retrieval",
            "sql": "sql_retrieval",
            "graph": "graph_retrieval",
            "hybrid": "vector_retrieval",
        }
        allowed_nodes = {mapping[a] for a in allowed if a in mapping} | (
            {"graph_retrieval"} if "hybrid" in allowed else set()
        )
        wanted &= allowed_nodes
    return [n for n in ("vector_retrieval", "sql_retrieval", "graph_retrieval") if n in wanted]


def primary_service(analysis: dict[str, Any]) -> str | None:
    for e in analysis.get("entities") or []:
        if e["type"] == "Service":
            return e["name"]
    return None


def primary_customer(analysis: dict[str, Any]) -> str | None:
    for e in analysis.get("entities") or []:
        if e["type"] == "Customer":
            return e["name"]
    return None
