"""
Synthesize answer node — Phase 10 (P10-8).

Asks the LLM to write a final answer that cites evidence items using
[n] citation markers.

The evidence items are numbered 1..N corresponding to the ev-NNN ids
assigned in collect_evidence.  The LLM receives a numbered list; the
answer must reference these by [1], [2], etc.

After synthesis, the guardrail pipeline is applied:
  1. add_safety_preamble — prepends the disclaimer
  2. validate_output     — redacts any forbidden phrases
  3. scrub_secrets       — removes credential-shaped strings
"""
from __future__ import annotations

import logging
from typing import Any

from backend.app.core.guardrails import add_safety_preamble, validate_output, scrub_secrets
from backend.app.core.llm import get_llm
from backend.app.schemas.common import ResearchState

logger = logging.getLogger(__name__)

_PROMPT = """You are a research assistant for NovaEnterprise.
Answer the following question using ONLY the evidence items provided.
Cite each piece of evidence with its number in square brackets, e.g. [1].
Be concise and factual.

Question: {question}

Evidence:
{evidence_block}

Answer (with inline citations):"""


def _build_evidence_block(evidence: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for i, ev in enumerate(evidence, 1):
        content = ev.get("content", "")
        source = ev.get("locator", ev.get("source_type", "unknown"))
        lines.append(f"[{i}] ({source}): {content[:300]}")
    return "\n".join(lines) if lines else "(no evidence available)"


def synthesize_answer(state: ResearchState) -> dict[str, Any]:
    """
    LangGraph node: produce a cited answer from the collected evidence.

    Returns:
      answer  str  — the final answer with safety preamble and citation markers
    """
    errors = list(state.get("errors") or [])
    question = state.get("question", "")
    evidence = state.get("evidence") or []

    try:
        evidence_block = _build_evidence_block(evidence)
        llm = get_llm()
        prompt = _PROMPT.format(question=question, evidence_block=evidence_block)
        result = llm.invoke(prompt)
        raw_answer = result.content if hasattr(result, "content") else str(result)
    except Exception as exc:
        logger.exception("synthesize_answer LLM failed")
        errors.append(f"synthesize_answer: {exc}")
        raw_answer = "Unable to synthesise an answer due to a retrieval error."

    # Apply guardrail pipeline
    safe_answer, violations = validate_output(raw_answer)
    if violations:
        errors.append(f"synthesize_answer: output violations: {violations}")
    safe_answer = add_safety_preamble(safe_answer)
    safe_answer = scrub_secrets(safe_answer)

    result_dict: dict[str, Any] = {"answer": safe_answer}
    if errors:
        result_dict["errors"] = errors
    return result_dict
