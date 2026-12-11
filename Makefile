# ── Platform detection ────────────────────────────────────────────────────────
ifeq ($(OS),Windows_NT)
    PY := .venv\Scripts\python.exe
else
    PY := python
endif

# Default canonical question (CLAUDE.md §1)
QUESTION ?= Which customers were impacted by the Payments API last quarter, \
what incidents occurred, which teams own those services, \
and what decisions were taken to prevent recurrence?

.PHONY: setup backend demo ingest seed-graph test

# ── Developer setup ───────────────────────────────────────────────────────────
setup:
	python -m venv .venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -e ".[dev]"
	@test -f .env || cp .env.example .env

# ── Backend server ────────────────────────────────────────────────────────────
backend:
	$(PY) -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8001 --reload

# ── Canonical demo ────────────────────────────────────────────────────────────
demo:
	$(PY) scripts/demo.py "$(QUESTION)"

# ── Data pipeline ─────────────────────────────────────────────────────────────
ingest:
	$(PY) -m rag.ingest

seed-graph:
	$(PY) -m rag.graph_store --seed

# ── Test suite ────────────────────────────────────────────────────────────────
test:
	$(PY) -m pytest tests/ -v --tb=short
