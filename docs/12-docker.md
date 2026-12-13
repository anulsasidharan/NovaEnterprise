# 12 – Docker: Five Containers, One Command

## What are we building?

A multi-stage backend image, a standalone frontend image, and a Compose stack of five services:
`frontend`, `backend`, `redis`, `qdrant`, `neo4j`.

## Why?

Up to this point the demo used in-memory stores. Docker is where students see the *real* dependencies:
a vector database, a graph database and a cache, each in its own container with its own health check.
It is also the exact shape that maps onto ECS, Container Apps and Cloud Run in the next stages.

## Which concept does it teach?

Multi-stage builds, non-root containers, health checks and start-up ordering, and configuration by
environment so the same image runs locally and in three clouds.

---

## 1. The backend image

```dockerfile
FROM python:3.12-slim AS builder          # stage 1: build the virtualenv (needs build-essential)
RUN python -m venv /opt/venv && /opt/venv/bin/pip install -r requirements.txt

FROM python:3.12-slim AS runtime          # stage 2: runtime only, no compilers
ENV PATH="/opt/venv/bin:$PATH" PYTHONPATH=/app:/app/backend \
    DATABASE_URL=sqlite+aiosqlite:////app/data/enterprise.db \
    CHECKPOINT_DB_PATH=/app/data/checkpoints.db SAMPLE_DATA_DIR=/app/sample_data
RUN groupadd --system app && useradd --system --gid app --create-home app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app backend ./backend    # plus agents, rag, memory, integrations, scripts, sample_data, database
USER app
EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD curl -fsS http://localhost:8001/health/live || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001", "--proxy-headers", "--forwarded-allow-ips", "*"]
```

Four things worth pausing on:

- **Build context is the project root** (`docker build -f backend/Dockerfile .`) because the image needs
  `agents/`, `rag/`, `memory/` and `integrations/` as well as `backend/`. `PYTHONPATH=/app:/app/backend`
  is the container version of the `PYTHONPATH` rule from `docs/CONVENTIONS.md`.
- **Non-root.** The `app` user owns `/app/data`; the container runs as uid 999.
- **`/health/live` for the health check**, not `/health/ready`. The comment in the file says why:
  *"Keep it cheap: /health/live does no I/O."* A readiness check that queries Neo4j on every probe would
  restart the container whenever Neo4j hiccuped.
- **`--proxy-headers --forwarded-allow-ips *`** so the app sees the real scheme and client IP behind an
  ALB / Application Gateway / Cloud Run front end.

## 2. The Compose stack

| Service | Image | Port | Health check |
|---|---|---|---|
| `backend` | built from `backend/Dockerfile` | 8001 | `curl /health/ready` |
| `frontend` | built from `frontend/Dockerfile` | 3001 | `wget /api/health` |
| `redis` | `redis:7-alpine` | 6379 | `redis-cli ping` |
| `qdrant` | `qdrant/qdrant:latest` | 6333 | HTTP |
| `neo4j` | `neo4j:5` | 7474, 7687 | `wget http://localhost:7474` |

The backend `depends_on` the three data services **`condition: service_healthy`**, so it never starts
against a half-open Neo4j. Compose overrides the in-memory defaults:

```yaml
REDIS_URL: redis://redis:6379/0
VECTOR_STORE: qdrant
QDRANT_URL: http://qdrant:6333
GRAPH_STORE: neo4j
NEO4J_URI: bolt://neo4j:7687
NEO4J_PASSWORD: ${NEO4J_PASSWORD:-password}
```

Named volumes (`backend_data`, `redis_data`, `qdrant_data`, `neo4j_data`) keep data across restarts;
`restart: unless-stopped` on every service.

## 3. What changes when you switch to Docker

Nothing in the code. `get_vector_store()` and `get_graph_store()` read `VECTOR_STORE` / `GRAPH_STORE` and
return a different implementation of the same protocol. `/health/ready` is the proof.

## Files to open

- `backend/Dockerfile`, `frontend/Dockerfile`
- `docker-compose.yml`
- `.dockerignore`
- `deployment/docker/docker-compose.prod.yml` – the same stack from a registry instead of a build context
- `deployment/docker/README.md`
- `tests/deployment/test_deployment_config.py`

## Command to run

```bash
docker compose up --build          # or: make docker
docker compose ps
curl -s localhost:8001/health/ready | python -m json.tool
curl -s localhost:3001/api/health
docker compose down -v             # stop and delete volumes
```

Neo4j Browser is on <http://localhost:7474> (`neo4j` / `password`); paste
`database/neo4j/seed.cypher` there to explore the graph by hand.

## What students should observe

All five containers reach `healthy`, and `/health/ready` now names real services instead of memory:

```json
{
    "status": "ready",
    "checks": {
        "database":     {"status": "ok", "detail": "sqlite"},
        "redis":        {"status": "ok", "detail": "real"},
        "vector_store": {"status": "ok", "detail": "qdrant http://qdrant:6333"},
        "graph_store":  {"status": "ok", "detail": "neo4j bolt://neo4j:7687"},
        "llm":          {"status": "ok", "detail": {"llm_provider": "fake", "...": "..."}}
    }
}
```

```text
$ curl -s localhost:3001/api/health
{"status":"ok","service":"novaenterprise-intelligence-frontend"}
```

Run the canonical question through this stack and it completes with the same result as the offline demo:

```text
status completed | complexity complex | strategies ['graph', 'sql', 'vector'] | confidence 0.95
duration_ms 12720
```

Same code, real Qdrant, real Neo4j, real Redis.

## Modification students can try

Stop just the graph database (`docker compose stop neo4j`) and re-run the question. `/health/ready` turns
`degraded`, the graph sub-questions record an error, and the answer arrives with caveats instead of
crashing. Then bring it back and compare. That is what a dependency failure should look like.

## Common errors

- Building the backend image from inside `backend/` – the context must be the project root.
- `depends_on` without `condition: service_healthy`: the backend starts before Neo4j accepts Bolt.
- Port 8001 already in use by a local `uvicorn`; `docker ps` and check before debugging phantom results.
- Neo4j refusing to start because the volume holds data from an older major version; `docker compose down -v`.
- Editing code and not rebuilding: `docker compose up --build`.

## Production extension

Pin image digests, add `docker scout` / Trivy scanning in CI (see `.github/workflows/security.yml`), push
to a registry per cloud, and move Qdrant and Neo4j to managed services (Qdrant Cloud, Neo4j Aura) so the
deployment carries only two stateless containers.
