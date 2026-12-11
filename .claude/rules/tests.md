---
paths:
  - "tests/**"
  - "frontend/**/*.test.ts"
  - "frontend/**/*.test.tsx"
---

# Test conventions

- Layout: `tests/unit/`, `tests/api/`, `tests/rag/`, `tests/evaluation/` (pytest). Frontend tests sit next to the code as `*.test.ts(x)`.
- Every test runs offline: `LLM_PROVIDER=fake`, `VECTOR_STORE=memory`, `GRAPH_STORE=memory`, SQLite, fakeredis. No network, Docker or API key.
- Each functional requirement (F1-F17 in docs/01-prd.md) maps to a file and a test; add the row and the test together.
- Name tests after the behaviour (`test_<behaviour>`), e.g. `test_canonical_question_end_to_end`.
- Run targeted tests with `.venv/Scripts/python.exe -m pytest <path>::<test>`; run `make test` for the full suite.
- Do not raise evaluation CI thresholds to match observed scores.
