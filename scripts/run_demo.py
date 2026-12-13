"""Run the canonical enterprise question through the research LangGraph in the terminal.

    python scripts/run_demo.py ["your own question"]

Prints decomposition, strategies, SQL, Cypher, evidence, verification and the cited answer.
Works fully offline with LLM_PROVIDER=fake.
"""

from __future__ import annotations

import asyncio
import sys

from agents.checkpointer import close_checkpointer
from agents.graph import reset_graph
from app.core.logging import setup_logging
from app.core.security import DEMO_USERS
from app.services.research_service import run_question
from app.services.seed_service import bootstrap_demo_data

CANONICAL = (
    "Which customers were impacted by the Payments API last quarter, what incidents occurred, "
    "which teams own those services, and what decisions were taken to prevent recurrence?"
)


def banner(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 70 - len(title)))


async def main() -> None:
    setup_logging()
    await bootstrap_demo_data()
    question = " ".join(sys.argv[1:]) or CANONICAL
    banner("QUESTION")
    print(question)
    result = await run_question(question, DEMO_USERS["analyst"].id)

    banner("ANALYSIS")
    a = result["analysis"] or {}
    print(
        f"complexity={result['complexity']}  entities={[e['name'] for e in a.get('entities', [])]}  time_range={a.get('time_range')}"
    )
    banner("QUERY DECOMPOSITION")
    for sq in result["subquestions"]:
        print(f"  {sq['id']} [{sq['strategy']:>6}] {sq['text']}  ({sq['status']})")
    banner("STRATEGIES USED")
    print("  ", ", ".join(result["strategies_used"]), f"(corrective rounds: {result['corrective_rounds']})")
    banner("SQL QUERIES")
    for q in result["sql_queries"]:
        print(
            f"  -- {q['subquestion_id']} ({q['row_count']} rows, {q['duration_ms']} ms){' ERROR ' + q['error'] if q['error'] else ''}"
        )
        print("  " + q["sql"].replace("\n", "\n  "))
    banner("GRAPH QUERIES")
    for q in result["graph_queries"]:
        print(f"  // {q['subquestion_id']} ({len(q['paths'])} paths)")
        print("  " + q["cypher"].replace("\n", "\n  "))
    banner("EVIDENCE")
    for i, ev in enumerate(result["evidence"], start=1):
        print(f"  [{i}] ({ev['source_type']}) {ev['title']}: {ev['snippet'][:110]}...")
    banner("VERIFICATION")
    v = result["verification"] or {}
    print(
        f"  supported ratio: {v.get('supported_ratio')}  ({sum(1 for c in v.get('claims', []) if c['supported'])}/{len(v.get('claims', []))} claims)"
    )
    banner("ANSWER")
    print(result["answer"]["text"] if result["answer"] else "(no answer)")
    if result["answer"] and result["answer"]["caveats"]:
        print("\nCaveats:")
        for c in result["answer"]["caveats"]:
            print("  -", c)
    banner("CITATIONS")
    for c in (result["answer"] or {}).get("citations", []):
        print(f"  [{c['label']}] {c['source_type']:>8}  {c['locator']}")
    banner("STATUS")
    print(
        f"  status={result['status']} citation_check={result['citation_check']} duration_ms={result['duration_ms']} tokens={result['token_usage']['total_tokens']}"
    )
    print("  memory used:", {k: len(v) for k, v in result["memory_used"].items()})
    await close_checkpointer()
    reset_graph()


if __name__ == "__main__":
    asyncio.run(main())
