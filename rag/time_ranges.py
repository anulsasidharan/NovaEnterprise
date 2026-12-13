"""Resolve natural-language time ranges ("last quarter", "Q2 2026") into ISO date bounds.

TEACHING POINT: the LLM says *what* period the user means; deterministic code
turns it into exact dates. Never let the model do date arithmetic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass
class TimeRange:
    label: str
    start: str  # ISO date, inclusive
    end: str  # ISO date, exclusive

    def to_dict(self) -> dict[str, str]:
        return {"label": self.label, "start": self.start, "end": self.end}


def _quarter_bounds(year: int, quarter: int) -> tuple[str, str]:
    start_month = 3 * (quarter - 1) + 1
    start = datetime(year, start_month, 1)
    end = datetime(year + 1, 1, 1) if quarter == 4 else datetime(year, start_month + 3, 1)
    return start.date().isoformat(), end.date().isoformat()


def resolve_time_range(text: str | None, now: datetime | None = None) -> TimeRange | None:
    if not text:
        return None
    now = now or datetime.now(UTC).replace(tzinfo=None)
    lowered = text.lower()
    current_q = (now.month - 1) // 3 + 1

    m = re.search(r"\bq([1-4])\s*(20\d{2})\b", lowered) or re.search(r"\b(20\d{2})\s*q([1-4])\b", lowered)
    if m:
        a, b = m.groups()
        quarter, year = (int(a), int(b)) if len(a) == 1 else (int(b), int(a))
        start, end = _quarter_bounds(year, quarter)
        return TimeRange(f"Q{quarter} {year}", start, end)
    if "last quarter" in lowered or "previous quarter" in lowered:
        year, quarter = (now.year - 1, 4) if current_q == 1 else (now.year, current_q - 1)
        start, end = _quarter_bounds(year, quarter)
        return TimeRange(f"Q{quarter} {year} (last quarter)", start, end)
    if "this quarter" in lowered or "current quarter" in lowered:
        start, end = _quarter_bounds(now.year, current_q)
        return TimeRange(f"Q{current_q} {now.year} (this quarter)", start, end)
    if "last month" in lowered:
        year, month = (now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)
        end_dt = datetime(now.year, now.month, 1)
        return TimeRange("last month", datetime(year, month, 1).date().isoformat(), end_dt.date().isoformat())
    if "this year" in lowered or "year to date" in lowered:
        return TimeRange(f"{now.year} YTD", f"{now.year}-01-01", f"{now.year + 1}-01-01")
    if "last year" in lowered:
        return TimeRange(str(now.year - 1), f"{now.year - 1}-01-01", f"{now.year}-01-01")
    m = re.search(r"\b(20\d{2})\b", lowered)
    if m:
        year = int(m.group(1))
        return TimeRange(str(year), f"{year}-01-01", f"{year + 1}-01-01")
    return None


def detect_time_phrase(question: str) -> str | None:
    """Return the time phrase found in a question (used when the LLM leaves time_range empty)."""
    patterns = [
        r"last quarter",
        r"previous quarter",
        r"this quarter",
        r"current quarter",
        r"last month",
        r"this year",
        r"year to date",
        r"last year",
        r"q[1-4]\s*20\d{2}",
        r"20\d{2}\s*q[1-4]",
        r"\b20\d{2}\b",
    ]
    lowered = question.lower()
    for p in patterns:
        m = re.search(p, lowered)
        if m:
            return m.group(0)
    return None
