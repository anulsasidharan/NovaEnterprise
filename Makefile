# NovaEnterprise Intelligence Platform - developer commands
# Works with GNU make on Linux/macOS/Git-Bash. Python env is managed by uv: deps live in pyproject.toml,
# pinned in uv.lock, installed into .venv by `make setup` (uv sync).

SHELL := /bin/bash
PY    := $(if $(wildcard .venv/Scripts/python.exe),.venv/Scripts/python.exe,.venv/bin/python)
export PYTHONPATH := $(CURDIR):$(CURDIR)/backend

.PHONY: help setup lock seed seed-graph ingest backend frontend frontend-install test lint format docker docker-down demo smoke mcp terraform-validate clean

help:
	@echo "make setup            uv sync (creates .venv from uv.lock) + copy .env"
	@echo "make lock             re-resolve uv.lock and regenerate requirements.txt (after editing deps)"
	@echo "make seed             load sample data into the database"
	@echo "make seed-graph       build the knowledge graph (Neo4j or memory) + database/neo4j/seed.cypher"
	@echo "make ingest           run the knowledge pipeline over sample_data/documents"
	@echo "make backend          run FastAPI on :8001 (reload)"
	@echo "make frontend         run Next.js on :3001"
	@echo "make test             pytest (offline, no keys needed)"
	@echo "make lint / format    ruff"
	@echo "make docker           docker compose up --build (frontend, backend, redis, qdrant, neo4j)"
	@echo "make demo             run the canonical enterprise question through the LangGraph"
	@echo "make smoke            smoke test against BASE_URL (default http://localhost:8001)"
	@echo "make terraform-validate   fmt + validate deployment/{aws,azure,gcp}"

setup:
	uv sync
	@test -f .env || cp .env.example .env
	@echo "done - edit .env then: make seed && make backend"

# TEACHING POINT: add/remove deps with `uv add <pkg>` / `uv add --dev <pkg>` / `uv remove <pkg>`;
# requirements.txt is a generated export kept for pip-only tooling (shared CI matrix, pip-audit).
lock:
	uv lock
	uv export --format requirements-txt --no-hashes --all-groups --no-emit-project -o requirements.txt

seed:
	$(PY) scripts/seed.py

seed-graph:
	$(PY) scripts/seed_graph.py

ingest:
	$(PY) scripts/ingest.py

backend:
	$(PY) -m uvicorn app.main:app --reload --port 8001 --app-dir backend

frontend-install:
	cd frontend && npm install

frontend:
	cd frontend && npm run dev

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check .
	cd frontend && npm run lint

format:
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

docker:
	docker compose up --build

docker-down:
	docker compose down

demo:
	$(PY) scripts/run_demo.py $(QUESTION)

smoke:
	BASE_URL=$${BASE_URL:-http://localhost:8001} $(PY) scripts/smoke_test.py

mcp:
	$(PY) -m integrations.mcp.client_example

terraform-validate:
	@for d in deployment/aws deployment/azure deployment/gcp; do \
	  if [ -f $$d/main.tf ]; then \
	    echo "== $$d"; terraform -chdir=$$d fmt -check -recursive || exit 1; \
	    terraform -chdir=$$d init -backend=false -input=false >/dev/null && terraform -chdir=$$d validate || exit 1; \
	  fi; done

clean:
	rm -rf data/*.db .pytest_cache .ruff_cache
