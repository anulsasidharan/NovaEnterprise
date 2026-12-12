# Phase 14 — Infrastructure Design Evolution

> This document explains the infrastructure wiring, container networking, and deployment
> topology changes introduced in Phase 14 (Evaluation and Delivery).
> Phase 14 wraps the entire platform in Docker containers, wires them together via
> Compose, and scaffolds the cloud delivery pipeline.

---

## Infrastructure Baseline (Phases 1–13)

After Phase 13, the platform runs as a local development setup.
Everything runs in one OS process (or two for backend + frontend dev servers).

```mermaid
graph TB
    subgraph DevMachine["Developer Machine (bare OS)"]
        subgraph BackendProc["Python Process"]
            UVICORN["uvicorn :8001\nFastAPI + LangGraph"]
            FAKEREDIS["fakeredis (in-process)"]
            SQLITE["SQLite data/enterprise.db"]
            INMEM["In-memory vector + graph stores"]
        end

        subgraph FrontendProc["Node Process"]
            NEXTDEV["next dev :3001"]
        end
    end

    BROWSER["Browser"] -->|":3001"| NEXTDEV
    NEXTDEV -->|"HTTP /api/v1/..."| UVICORN

    note["No isolation, no repeatable deployment,\nno quality measurement"]
    style note fill:#fff9c4
```

---

## P14-1 to P14-3: Evaluation Infrastructure

Before packaging, we add an evaluation harness that runs against the live backend.

```mermaid
graph LR
    subgraph EvalHarness["Evaluation Harness — NEW P14-1 to P14-3"]
        JSON["eval_cases.json\n6 test questions\n+expected outcomes"]
        EVAL["evaluate.py\nResearchService.run_workflow()\nfor each case"]
        METRICS["6 metrics computed\nin-process"]
        GATE["test_evaluation.py\npytest CI gate\nthresholds below observed"]
    end

    subgraph LiveWorkflow["Live Workflow (Phase 11-13)"]
        RS["ResearchService\nLangGraph workflow\nSQLite + in-memory"]
    end

    JSON --> EVAL --> RS
    RS --> METRICS --> GATE

    style EvalHarness fill:#e8f5e9
```

**Key wiring detail:** The evaluation script imports `ResearchService` directly (no HTTP). This means:
- Evaluation is **offline** — no server to start, no ports to open
- Tests run in the same process as CI
- Fake LLM and in-memory stores keep it deterministic

---

## P14-4: Docker Compose Network Topology

Phase 14 wraps everything in Docker containers connected via a named bridge network.

```mermaid
graph TB
    subgraph Host["Host Machine"]
        subgraph NovaNet["nova-net (Docker bridge network)"]
            subgraph BackendContainer["backend container\npython:3.12-slim"]
                UV["uvicorn\nbackend.app.main:app"]
                FAKE_R["fakeredis (in-process)"]
                SQLITE2["SQLite /app/data/"]
                INMEM2["in-memory stores"]
                UV --> FAKE_R
                UV --> SQLITE2
                UV --> INMEM2
            end

            subgraph FrontendContainer["frontend container\nnode:22-alpine"]
                NODE["node server.js\n(Next.js standalone)"]
            end

            subgraph RedisContainer["redis container\nredis:7-alpine\n(profile: production)"]
                REDIS_SRV["redis-server :6379"]
            end
        end

        subgraph Volumes["Docker Volumes"]
            VOL["nova-data\n/app/data → SQLite + memory.db"]
        end
    end

    BROWSER2["Browser"] -->|"localhost:3001"| NODE
    NODE -->|"http://backend:8001\n(Docker DNS)"| UV
    BackendContainer -->|"mounts"| VOL

    PORT_BE["localhost:8001"] -->|"port forward"| UV
    PORT_FE["localhost:3001"] -->|"port forward"| NODE

    style NovaNet fill:#f3e5f5
    style BackendContainer fill:#e8f5e9
    style FrontendContainer fill:#e3f2fd
    style RedisContainer fill:#fff9c4
```

**Docker DNS:** Inside the `nova-net` network, the backend container is reachable as `backend:8001` from the frontend container. Docker handles the name resolution automatically — no IP addresses needed.

---

## Health Check Flow

The frontend container uses `depends_on: condition: service_healthy` — it won't start until the backend passes its health check.

```mermaid
sequenceDiagram
    participant DC as docker compose up
    participant BE as backend container
    participant HC as Docker healthcheck
    participant FE as frontend container

    DC->>BE: Start backend
    BE->>BE: uvicorn startup<br/>load sample data<br/>build in-memory stores
    loop Every 10s (up to 5 retries)
        HC->>BE: curl http://localhost:8001/health/ready
        BE-->>HC: 200 OK {"status":"ok"}
    end
    HC-->>DC: healthy
    DC->>FE: Start frontend (depends_on satisfied)
    FE->>FE: node server.js
    FE-->>DC: running :3001
```

---

## Dockerfile Build Layers

### Backend (single-stage)

```mermaid
graph TD
    subgraph BackendLayers["backend/Dockerfile layers"]
        L1["FROM python:3.12-slim\n(base image, ~150MB)"]
        L2["RUN apt-get install curl\n(for healthcheck)"]
        L3["COPY requirements.txt\nRUN pip install\n(cached when deps unchanged)"]
        L4["COPY backend/ agents/ rag/\nmemory/ integrations/ sample_data/"]
        L5["ENV PYTHONPATH=/app\nEXPOSE 8001\nCMD uvicorn"]
    end
    L1 --> L2 --> L3 --> L4 --> L5
    note["L3 is the expensive layer.\nCached as long as requirements.txt unchanged."]
    style note fill:#fff9c4
```

### Frontend (multi-stage — keeps production image small)

```mermaid
graph TD
    subgraph Stage1["Stage 1: builder (node:22-alpine)"]
        F1["COPY package.json\nRUN npm ci"]
        F2["COPY frontend source\nRUN npm run build\n→ .next/standalone"]
    end

    subgraph Stage2["Stage 2: runner (node:22-alpine, fresh)"]
        F3["COPY .next/standalone\n(only the production bundle)"]
        F4["COPY .next/static + public\nEXPOSE 3001\nCMD node server.js"]
    end

    F1 --> F2 --> F3 --> F4

    note2["Multi-stage: Stage 1 is discarded.\nFinal image has NO dev tools,\nno node_modules, no source maps.\n~50MB vs ~500MB single-stage."]
    style note2 fill:#fff9c4
    style Stage1 fill:#fce4ec
    style Stage2 fill:#e8f5e9
```

---

## P14-5: GitHub Actions CI Pipeline

The CI pipeline runs on every push and PR. It uses GitHub's hosted runners (Ubuntu VMs).

```mermaid
graph LR
    subgraph Trigger["Trigger"]
        PUSH2["git push\nmain / feat/**"]
        PR["pull_request\n→ main"]
    end

    subgraph GHA["GitHub Actions (ubuntu-latest)"]
        subgraph Parallel["Parallel jobs"]
            J1["test-backend\n1. pip install\n2. pytest unit/\n3. pytest api/\n4. pytest rag/\n5. python demo.py\n6. python evaluate.py"]
            J3["test-frontend\n1. npm install\n2. npm run type-check"]
            J4["lint\n1. pip install ruff\n2. ruff check ."]
        end
        J2["test-evaluation\n(needs: test-backend)\npytest test_evaluation.py\n-k not slow"]
    end

    PUSH2 & PR --> Parallel
    J1 --> J2

    style GHA fill:#e8f5e9
    style Parallel fill:#f3e5f5
```

---

## P14-5: Cloud Deployment Path (Terraform Scaffold)

The Terraform scaffold defines the AWS resources for the production deployment path.

```mermaid
graph TB
    subgraph TF["terraform/ (scaffold — not provisioned by default)"]
        TF_M["main.tf\naws_ecs_cluster\naws_ecr_repository × 2"]
        TF_V["variables.tf\naws_region, environment\ncpu/memory per service"]
    end

    subgraph AWS["AWS Cloud"]
        subgraph ECR["Elastic Container Registry"]
            ECR_B["nova-enterprise-backend\n(image repository)"]
            ECR_F["nova-enterprise-frontend\n(image repository)"]
        end

        subgraph ECS["ECS Cluster: nova-enterprise-dev"]
            TASK_B["Backend Task\n512 CPU / 1024 MB\nimage: ECR_B"]
            TASK_F["Frontend Task\n256 CPU / 512 MB\nimage: ECR_F"]
        end

        ALB2["Application Load Balancer\n:443 (HTTPS)"]
    end

    TF_M --> ECR_B & ECR_F & ECS
    ALB2 --> TASK_F
    TASK_F -->|"http://backend:8001"| TASK_B

    CI_PUSH["CI: docker push"] --> ECR_B & ECR_F

    style TF fill:#e8f5e9
    style AWS fill:#e3f2fd
```

---

## Full End-to-End Delivery Flow

```mermaid
sequenceDiagram
    participant DEV as Developer
    participant GIT as GitHub
    participant GHA as GitHub Actions
    participant ECR as AWS ECR
    participant ECS as AWS ECS

    DEV->>GIT: git push feat/my-change
    GIT->>GHA: Trigger CI workflow
    GHA->>GHA: Run 271+ tests (offline)
    GHA->>GHA: Run 6 eval metrics
    GHA->>GHA: Type-check frontend
    GHA-->>GIT: CI: all pass
    DEV->>GIT: Merge PR to main
    GIT->>GHA: Trigger deploy workflow
    GHA->>GHA: docker build backend + frontend
    GHA->>ECR: docker push images
    ECR-->>ECS: ECS picks up new image tag
    ECS->>ECS: Rolling update (zero downtime)
    ECS-->>DEV: Deployment complete
```

---

## Environment Variable Flow (Dev → Docker → Cloud)

```mermaid
graph LR
    subgraph LocalDev["Local Dev (.env)"]
        ENV_LOCAL["LLM_PROVIDER=fake\nVECTOR_STORE=memory\nUSE_FAKE_REDIS=true"]
    end

    subgraph DockerCompose2["docker-compose.yml"]
        ENV_DC["LLM_PROVIDER=${LLM_PROVIDER:-fake}\n(inherits from shell or uses default)"]
    end

    subgraph DockerfileBuild["Dockerfile ENV (build defaults)"]
        ENV_DF["LLM_PROVIDER=fake\n(overridden at runtime)"]
    end

    subgraph CloudDeploy["Cloud (ECS task definition)"]
        ENV_ECS["LLM_PROVIDER=openai\nVECTOR_STORE=qdrant\nUSE_FAKE_REDIS=false\n(from Secrets Manager)"]
    end

    ENV_LOCAL -->|"dev run"| ENV_DF
    ENV_DC -->|"compose override"| ENV_DF
    ENV_ECS -->|"production override"| ENV_DF

    note3["Same image, different config.\nOffline default is always fake/memory."]
    style note3 fill:#fff9c4
```

**Status:** Completed ✅
