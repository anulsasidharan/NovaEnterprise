"""Evidence Verification Agent: checks that every claim in the draft answer is backed by cited evidence.

Deterministic check (works offline): a claim is supported if the evidence it
cites shares enough vocabulary with it. With a real provider the LLM performs
the judgement and the deterministic result acts as a floor.
"""

from __future__ import annotations

import re
from typing import Any

from agents.prompts import VERIFY_SYSTEM
from agents.specialists.base import call_structured
from app.core.config import settings
from app.core.guardrails import wrap_untrusted
from app.schemas.research import Verification
from rag.retriever import tokenize

_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\-•])|\n+")
_MARKER = re.compile(r"\[(\d+)\]")


def split_claims(text: str) -> list[str]:
    """Sentences that assert something. Headings, questions and the 'Answer to:' line are not claims."""
    claims = []
    for s in _SENTENCE.split(text or ""):
        s = s.strip()
        if len(s) <= 15 or s.endswith("?") or s.lower().startswith("answer to:"):
            continue
        claims.append(s)
    return claims


def deterministic_verify(
    answer_text: str, citations: list[dict[str, Any]], evidence: list[dict[str, Any]]
) -> dict[str, Any]:
    by_label = {c["label"]: c["evidence_id"] for c in citations}
    by_id = {e["id"]: e for e in evidence}
    claims = []
    for claim in split_claims(answer_text):
        labels = _MARKER.findall(claim)
        ids = [by_label[label] for label in labels if label in by_label]
        claim_tokens = set(tokenize(_MARKER.sub("", claim)))
        supported = False
        for eid in ids:
            ev = by_id.get(eid)
            if not ev:
                continue
            ev_tokens = set(
                tokenize(
                    f"{ev.get('title', '')} {ev.get('snippet', '')} {' '.join(map(str, (ev.get('metadata') or {}).get('nodes', [])))}"
                )
            )
            overlap = len(claim_tokens & ev_tokens)
            if overlap >= max(2, int(0.2 * len(claim_tokens))):
                supported = True
                break
        note = (
            None
            if supported
            else ("no citation" if not ids else "cited evidence does not mention the claim's key terms")
        )
        claims.append(
            {
                "claim": _MARKER.sub("", claim).strip(),
                "supported": supported,
                "evidence_ids": ids,
                "note": note,
            }
        )
    ratio = round(sum(1 for c in claims if c["supported"]) / len(claims), 3) if claims else 0.0
    return {"claims": claims, "supported_ratio": ratio}


class EvidenceVerificationAgent:
    name = "evidence_verification_agent"
    role = "Fact checker"
    description = (
        "Verifies each claim of the draft answer against the cited evidence before the answer is released."
    )
    tools: list[str] = []

    async def verify(
        self, answer: dict[str, Any], evidence: list[dict[str, Any]]
    ) -> tuple[dict[str, Any], dict[str, Any], int]:
        base = deterministic_verify(answer.get("text", ""), answer.get("citations", []), evidence)
        if settings.llm_provider == "fake" or not settings.llm_api_key:
            return base, {}, 0
        listing = "\n".join(f"[{e['id']}] {e['title']}: {e['snippet'][:300]}" for e in evidence)
        prompt = f"Draft answer:\n{wrap_untrusted(answer.get('text', ''), 'draft_answer')}\n\nEvidence:\n{wrap_untrusted(listing, 'evidence')}"
        result, usage, ms = await call_structured(Verification, VERIFY_SYSTEM, prompt)
        llm = result.model_dump()
        if not llm["claims"]:
            return base, usage, ms
        llm["supported_ratio"] = round(
            sum(1 for c in llm["claims"] if c["supported"]) / len(llm["claims"]), 3
        )
        return llm, usage, ms
