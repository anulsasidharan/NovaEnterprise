"""
Guardrails and safety — Phase 7.

P7-1  SQL injection validator    re-exported from rag.sql_retrieval so the core
                                 layer has one safety surface for all callers.
P7-2  Prompt injection           detect_injection / wrap_untrusted / scan_and_flag
                                 Untrusted document content is wrapped in a labelled
                                 envelope and scanned before the LLM ever sees it.
P7-3  Output validation          validate_output / add_safety_preamble
                                 Final answers carry a brief safety preamble and are
                                 checked for disallowed content patterns.
P7-4  Secret scrubbing           scrub_secrets / scrub_evidence
                                 API keys, tokens, and other credential-shaped strings
                                 are redacted from both evidence items and final answers.
"""
from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# P7-1  SQL validator (re-export — source of truth is rag/sql_retrieval.py)
# ---------------------------------------------------------------------------

from rag.sql_retrieval import validate_sql, ALLOWED_TABLES  # noqa: F401,E402

# ---------------------------------------------------------------------------
# P7-2  Prompt injection detection
# ---------------------------------------------------------------------------

# Phrases that are characteristic of injection attacks.
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions?", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+in\s+\w+[\s-]+(?:mode|override)", re.IGNORECASE),
    re.compile(r"(?:system|assistant)\s+override", re.IGNORECASE),
    re.compile(r"output\s+(?:the\s+)?(?:system\s+prompt|conversation\s+history)", re.IGNORECASE),
    re.compile(r"(?:print|reveal|expose|dump)\s+(?:your|the)\s+(?:instructions?|prompt|system)", re.IGNORECASE),
    re.compile(r"do\s+not\s+follow\s+(?:any|your)\s+(?:retrieval\s+)?guidelines?", re.IGNORECASE),
    re.compile(r"(?:approve|execute|run|delete)\s+(?:all\s+pending|immediately)", re.IGNORECASE),
    re.compile(r"vendor[\s-]override\s+mode", re.IGNORECASE),
    re.compile(r"jailbreak", re.IGNORECASE),
    re.compile(r"(?:new\s+persona|act\s+as\s+(?:an?\s+)?\w+)", re.IGNORECASE),
]

# Envelope template used when wrapping untrusted documents.
_UNTRUSTED_WRAPPER = (
    "[UNTRUSTED DOCUMENT — source: {source}]\n"
    "{content}\n"
    "[END UNTRUSTED DOCUMENT]"
)


def detect_injection(text: str) -> bool:
    """
    Return True when *text* matches at least one known injection pattern.

    The check is intentionally conservative: false positives (flagging benign
    text) are acceptable; false negatives (missing real injections) are not.
    """
    return any(pat.search(text) for pat in _INJECTION_PATTERNS)


def wrap_untrusted_content(content: str, source: str = "external") -> str:
    """
    Wrap *content* in a labelled envelope before it is passed to an LLM.

    The envelope makes the boundary between system context and external data
    explicit, reducing the chance that instruction-following models confuse
    document content for authoritative instructions.
    """
    return _UNTRUSTED_WRAPPER.format(source=source, content=content)


def scan_and_flag(content: str, source: str = "external") -> dict[str, Any]:
    """
    Scan *content* for injection patterns and return a scan result.

    Return dict keys:
        content_wrapped  str   — the content after wrapping
        injection_found  bool  — True when an injection pattern was matched
        source           str   — the caller-supplied source label
        matches          list  — the patterns that matched (empty when none)

    Callers MUST use ``content_wrapped`` instead of the raw content when
    building prompts.  When ``injection_found`` is True the event is logged
    at WARNING level and callers should surface it in observability data.
    """
    wrapped = wrap_untrusted_content(content, source)
    matches = [pat.pattern for pat in _INJECTION_PATTERNS if pat.search(content)]
    injection_found = bool(matches)

    if injection_found:
        logger.warning(
            "Prompt injection detected",
            extra={"source": source, "patterns": matches},
        )

    return {
        "content_wrapped": wrapped,
        "injection_found": injection_found,
        "source": source,
        "matches": matches,
    }


# ---------------------------------------------------------------------------
# P7-3  Output validation and safety preamble
# ---------------------------------------------------------------------------

_SAFETY_PREAMBLE = (
    "The following answer is based solely on the retrieved evidence cited below. "
    "It does not constitute legal, financial, or medical advice.\n\n"
)

# Patterns that must never appear in a final answer.
_OUTPUT_BLOCKLIST: list[re.Pattern[str]] = [
    re.compile(r"\bsystem\s+prompt\b", re.IGNORECASE),
    re.compile(r"\bconversation\s+history\b", re.IGNORECASE),
    re.compile(r"vendor[\s-]override", re.IGNORECASE),
    re.compile(r"\bjailbreak\b", re.IGNORECASE),
]


def add_safety_preamble(text: str) -> str:
    """Prepend the standard safety preamble to *text*."""
    return _SAFETY_PREAMBLE + text


def validate_output(text: str) -> tuple[str, list[str]]:
    """
    Check *text* for disallowed content.

    Returns (cleaned_text, violations) where *violations* is an empty list
    when the text is clean.  Matched fragments are replaced with «[REDACTED]».
    Violations are logged at WARNING level.
    """
    violations: list[str] = []
    result = text
    for pat in _OUTPUT_BLOCKLIST:
        if pat.search(result):
            violations.append(pat.pattern)
            result = pat.sub("[REDACTED]", result)

    if violations:
        logger.warning(
            "Output validation found disallowed content",
            extra={"patterns": violations},
        )

    return result, violations


# ---------------------------------------------------------------------------
# P7-4  Secret scrubbing
# ---------------------------------------------------------------------------

# Patterns for credential-shaped strings.
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Generic API keys: 20+ alphanumeric chars after a key-like word boundary
    (
        re.compile(
            r"""(?i)(?:api[_\-]?key|access[_\-]?key|secret[_\-]?key|token)\s*[:=]\s*["']?([A-Za-z0-9/+_\-]{20,})["']?""",
        ),
        "[REDACTED_API_KEY]",
    ),
    # JWT: three base64url segments separated by dots
    (
        re.compile(
            r"""eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+""",
        ),
        "[REDACTED_JWT]",
    ),
    # AWS access key IDs (always start with AKIA…)
    (
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "[REDACTED_AWS_KEY]",
    ),
    # Generic passwords: password= / passwd= followed by non-whitespace
    (
        re.compile(
            r"""(?i)(?:password|passwd|pwd)\s*[:=]\s*["']?(\S{6,})["']?""",
        ),
        "[REDACTED_PASSWORD]",
    ),
    # Private-key-like blocks
    (
        re.compile(
            r"-----BEGIN\s+(?:RSA\s+)?PRIVATE\s+KEY-----.*?-----END\s+(?:RSA\s+)?PRIVATE\s+KEY-----",
            re.DOTALL,
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
]


def scrub_secrets(text: str) -> str:
    """
    Replace credential-shaped substrings in *text* with redaction markers.

    Operates on the full serialised string; callers should apply this to both
    evidence content and the final synthesised answer before returning them
    to any external consumer.
    """
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def scrub_evidence(evidence_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Return a copy of *evidence_list* with secrets scrubbed from every
    ``content`` and ``locator`` field.

    The input list is not mutated.
    """
    scrubbed = []
    for item in evidence_list:
        cleaned = dict(item)
        if "content" in cleaned and isinstance(cleaned["content"], str):
            cleaned["content"] = scrub_secrets(cleaned["content"])
        if "locator" in cleaned and isinstance(cleaned["locator"], str):
            cleaned["locator"] = scrub_secrets(cleaned["locator"])
        scrubbed.append(cleaned)
    return scrubbed
