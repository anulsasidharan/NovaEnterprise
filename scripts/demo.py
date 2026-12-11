"""
Stub demo runner — Phase 2 will replace this with the real LangGraph workflow.
Exit 0 so CI smoke-tests pass while the backend is being built.
"""
import sys


def main(question: str) -> None:
    print(f"[demo] question: {question!r}")
    print("[demo] Backend workflow not yet implemented — Phase 2 in progress.")
    print("[demo] Exit 0 (CI stub)")


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else (
        "Which customers were impacted by the Payments API last quarter, "
        "what incidents occurred, which teams own those services, "
        "and what decisions were taken to prevent recurrence?"
    )
    main(q)
    sys.exit(0)
