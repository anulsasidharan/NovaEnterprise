"""Answer Synthesis Agent: turns evidence into a cited answer.

TEACHING POINT: we first build a *grounding outline* deterministically - one
bullet of facts per sub-question, each already tagged with its citation
number. A real LLM rewrites the outline into prose but must keep the [n]
markers; the fake provider returns the outline itself. Either way every
sentence in the answer traces back to evidence the UI can show.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from agents.prompts import SYNTHESIZE_SYSTEM
from agents.specialists.base import call_structured
from app.core.config import settings
from app.core.guardrails import wrap_untrusted


class DraftAnswer(BaseModel):
    text: str = Field(description="The answer with [n] citation markers")
    confidence: float = Field(default=0.7, ge=0, le=1)
    caveats: list[str] = Field(default_factory=list)


def build_citations(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    citations = []
    for idx, ev in enumerate(evidence, start=1):
        citations.append(
            {
                "id": f"cit-{idx}",
                "evidence_id": ev["id"],
                "label": str(idx),
                "source_type": ev["source_type"],
                "title": ev["title"],
                "locator": (ev.get("metadata") or {}).get("locator") or ev["id"],
            }
        )
    return citations


def _fact_from_evidence(ev: dict[str, Any]) -> str:
    meta = ev.get("metadata") or {}
    if ev["source_type"] == "sql":
        rows = meta.get("rows") or []
        if not rows:
            return ev["snippet"][:200]
        keys = list(rows[0].keys())
        primary = keys[0]
        values = []
        for row in rows[:8]:
            label = str(row.get(primary))
            extra = [str(row[k]) for k in keys[1:3] if row.get(k) not in (None, "")]
            values.append(f"{label} ({', '.join(extra)})" if extra else label)
        return f"records show: {'; '.join(values)}"
    if ev["source_type"] == "graph":
        nodes = meta.get("nodes") or []
        return f"the knowledge graph links: {', '.join(nodes[:10])}"
    # documents: one clean sentence per bullet (strip markdown bullets/bold, keep the first sentence)
    snippet = re.sub(r"\s+", " ", ev["snippet"].replace("**", "")).strip()
    snippet = re.sub(r"^(?:[-*]\s*)+", "", snippet)
    first = re.split(r"(?<=[.!?])\s+(?=[A-Z-])", snippet, maxsplit=1)[0].strip()
    first = first if len(first) > 30 else snippet[:220]
    return first[:260].rstrip(".") + ("..." if len(first) > 260 else "")


def build_outline(
    question: str,
    subquestions: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    citations: list[dict[str, Any]],
) -> str:
    label_of = {c["evidence_id"]: c["label"] for c in citations}
    lines = [f"Answer to: {question.strip()}", ""]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for ev in evidence:
        grouped.setdefault((ev.get("metadata") or {}).get("subquestion_id") or "general", []).append(ev)
    for sq in subquestions or [{"id": "general", "text": question}]:
        items = grouped.get(sq["id"], [])
        lines.append(f"{sq['text']}")
        if not items:
            lines.append("- No supporting evidence was found for this part; treat it as unanswered.")
        for ev in items[:3]:
            lines.append(f"- {_fact_from_evidence(ev)} [{label_of[ev['id']]}]")
        lines.append("")
    leftovers = grouped.get("general", []) if subquestions else []
    for ev in leftovers[:2]:
        lines.append(f"- {_fact_from_evidence(ev)} [{label_of[ev['id']]}]")
    return "\n".join(lines).strip()


class AnswerSynthesisAgent:
    name = "answer_synthesis_agent"
    role = "Writer"
    description = "Combines verified evidence into a final answer with numbered citations and caveats."
    tools: list[str] = []

    async def synthesize(
        self,
        question: str,
        subquestions: list[dict[str, Any]],
        evidence: list[dict[str, Any]],
        missing: list[str],
    ) -> tuple[dict[str, Any], dict[str, Any], int]:
        citations = build_citations(evidence)
        outline = build_outline(question, subquestions, evidence, citations)
        caveats = [f"No evidence found for: {m}" for m in missing]
        coverage = 1.0 - (len(missing) / max(1, len(subquestions or [1])))
        confidence = round(min(0.95, 0.4 + 0.5 * coverage + (0.05 if len(evidence) >= 4 else 0)), 2)

        if settings.llm_provider == "fake" or not settings.llm_api_key or not evidence:
            return (
                {"text": outline, "citations": citations, "confidence": confidence, "caveats": caveats},
                {},
                0,
            )

        numbered = "\n".join(
            f"[{c['label']}] ({c['source_type']}) {c['title']}: {ev['snippet'][:400]}"
            for c, ev in zip(citations, evidence, strict=False)
        )
        prompt = (
            f"Question: {wrap_untrusted(question, 'user_question')}\n\nGrounding outline (keep the [n] markers):\n{outline}\n\n"
            f"Evidence:\n{wrap_untrusted(numbered, 'evidence')}"
        )
        draft, usage, ms = await call_structured(DraftAnswer, SYNTHESIZE_SYSTEM, prompt)
        text = draft.text if "[" in draft.text else outline  # never lose the citations
        return (
            {
                "text": text,
                "citations": citations,
                "confidence": min(confidence, draft.confidence or confidence),
                "caveats": caveats + draft.caveats,
            },
            usage,
            ms,
        )
