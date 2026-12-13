# Docker deployment notes (Project 2)

| File | Purpose |
|------|---------|
| `../../docker-compose.yml` | local development stack: frontend, backend, redis, qdrant, neo4j (build from source) |
| `docker-compose.prod.yml` | same topology using **pre-built images** from a registry (ECR / ACR / Artifact Registry) |
| `../../backend/Dockerfile` | multi-stage backend image (non-root, HEALTHCHECK, `PYTHONPATH=/app:/app/backend`) |
| `../../frontend/Dockerfile` | multi-stage Next.js standalone image (non-root, HEALTHCHECK on `/api/health`) |

```bash
# build + run everything locally
docker compose up --build
# production-style run with registry images
REGISTRY=123456789012.dkr.ecr.eu-west-1.amazonaws.com TAG=$(git rev-parse --short HEAD) \
  docker compose -f deployment/docker/docker-compose.prod.yml up -d
```

Neo4j and Qdrant run as containers here; in the cloud they map to Neo4j Aura / Qdrant Cloud (or containers
for demos) - see `../aws`, `../azure`, `../gcp` and `docs/15-cloud-deployment.md`.
