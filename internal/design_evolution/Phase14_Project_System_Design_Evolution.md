# Phase 14 — Project System Design Evolution

> This document traces how the system design grows across the five sub-tasks of Phase 14.
> Each diagram shows the state of the architecture **at the end of that sub-task group**.

---

## Overview of Phase 14 (Evaluation and Delivery)

| Sub-Task | Deliverable | Purpose |
|----------|------------|---------|
| P14-1 | eval_cases.json | 6 known questions with expected results |
| P14-2 | evaluate.py | Script computing 6 quality metrics |
| P14-3 | test_evaluation.py | CI gate with thresholds below observed scores |
| P14-4 | Dockerfiles + docker-compose.yml | Containerised deployment |
| P14-5 | Terraform + GitHub Actions | Cloud infra blueprint + automated CI |

---

## System State Inherited from Phase 13

After Phase 13, the platform is functionally complete: full backend pipeline + Next.js frontend.
What is missing is quality verification and deployment infrastructure.

```mermaid
flowchart LR
    subgraph Complete["Phases 1-13 (Complete)"]
        FE["Next.js Frontend\n(:3001)"]
        BE["FastAPI Backend\n(:8001)"]
        WF["LangGraph\n13-node Workflow"]
        STORES["Vector + Graph + SQL\n(in-memory / SQLite)"]
    end

    FE -->|HTTP| BE
    BE --> WF
    WF --> STORES

    GAP["Gap: no quality measurement,\nno deployment infrastructure"]
    style GAP fill:#fff9c4
```

---

## P14-1: Evaluation Dataset Added

A JSON file with 6 test questions and expected outcomes is added to `tests/evaluation/datasets/`.

```mermaid
flowchart TD
    subgraph EvalDataset["tests/evaluation/datasets/ — NEW P14-1"]
        EC["eval_cases.json\n6 cases:\n• canonical (Payments API)\n• simple (data retention)\n• sql_graph, graph_vector\n• hybrid, sql"]
    end

    subgraph Platform["Platform (Phases 1-13)"]
        BE2["FastAPI + Workflow"]
    end

    EC -->|"question + expected.complexity\nexpected.strategies_used\nexpected.min_evidence_count"| BE2
    BE2 -->|"actual result"| CHECK["Compare actual vs expected"]

    style EvalDataset fill:#e8f5e9
    style CHECK fill:#e3f2fd
```

**Key design decision:** Expected results are described as constraints (e.g. `min_sub_questions: 3`), not exact strings. This makes the test robust to LLM answer variation while still catching routing/retrieval regressions.

---

## P14-2: Evaluation Script — Six Metrics

`evaluate.py` runs all 6 cases through the live workflow and computes 6 quality metrics.

```mermaid
flowchart LR
    subgraph EvalScript["evaluate.py — NEW P14-2"]
        LOAD["load_cases()\nread eval_cases.json"]
        RUN["run_case(case)\ncall ResearchService\nfor each case"]
        COMPUTE["compute_metrics(results)\n6 calculations"]
        REPORT["print_report(metrics)\nmetric table"]
    end

    subgraph Metrics["6 Quality Metrics"]
        M1["retrieval_relevance\n≥ 1 evidence item?"]
        M2["sql_correctness\nsql cases used sql?"]
        M3["graph_correctness\ngraph cases used graph?"]
        M4["multi_hop\ncomplex → ≥3 sub-qs?"]
        M5["citation_support\ncitation_valid=True?"]
        M6["answer_grounding\nanswer contains [1]?"]
    end

    LOAD --> RUN --> COMPUTE
    COMPUTE --> M1 & M2 & M3 & M4 & M5 & M6
    M1 & M2 & M3 & M4 & M5 & M6 --> REPORT

    style EvalScript fill:#e8f5e9
    style Metrics fill:#e3f2fd
```

---

## P14-3: CI Gate with Thresholds

`test_evaluation.py` adds a pytest-based CI gate. Thresholds are deliberately below observed scores.

```mermaid
flowchart TD
    subgraph CIGate["test_evaluation.py — NEW P14-3"]
        T1["test_eval_cases_load\n(schema validation)"]
        T2["test_threshold_check_logic\n(unit test for check_threshold)"]
        T3["test_compute_metrics_all_completed\n(unit test for metrics math)"]
        T4["test_evaluation_metrics_meet_ci_thresholds\n(slow: live workflow run)"]
    end

    subgraph Thresholds["CI Thresholds (below observed)"]
        TH["retrieval_relevance ≥ 0.50\n(observed: 1.00)\nsql_correctness ≥ 0.50\n(observed: 1.00)\nmulti_hop ≥ 0.50\n(observed: 1.00)"]
    end

    T4 -->|"asserts"| Thresholds

    note["Why below observed?\nSo CI catches regressions\nnot noise."]
    style note fill:#fff9c4
    style CIGate fill:#e8f5e9
```

---

## P14-4: Containerised Deployment

Docker containers wrap both backend and frontend. docker-compose.yml orchestrates them.

```mermaid
flowchart TB
    subgraph DockerCompose["docker-compose.yml — NEW P14-4"]
        subgraph NovaNet["nova-net (bridge network)"]
            BACK["backend container\npython:3.12-slim\nport 8001\nhealthcheck: /health/ready"]
            FRONT["frontend container\nnode:22-alpine\nport 3001\nwaits for backend healthy"]
            REDIS["redis container\nredis:7-alpine\nport 6379\nprofile: production"]
        end

        VOL["nova-data volume\n(SQLite + memory.db)"]
    end

    BACK -->|"mounts"| VOL
    FRONT -->|"NEXT_PUBLIC_API_URL=\nhttp://backend:8001"| BACK
    BACK -.->|"profile: production"| REDIS

    USER["User\nbrowser"] -->|":3001"| FRONT
    FRONT -->|"HTTP /api/v1/..."| BACK

    style DockerCompose fill:#e8f5e9
    style NovaNet fill:#f3e5f5
```

**Container build layers:**

```mermaid
flowchart LR
    subgraph BackendBuild["backend/Dockerfile"]
        B1["FROM python:3.12-slim"]
        B2["COPY requirements.txt\nRUN pip install"]
        B3["COPY source code\n(backend/ agents/ rag/ memory/)"]
        B4["EXPOSE 8001\nCMD uvicorn"]
    end

    subgraph FrontendBuild["frontend/Dockerfile (multi-stage)"]
        F1["Stage 1: builder\nFROM node:22-alpine\nnpm build"]
        F2["Stage 2: runner\nCOPY .next/standalone\nEXPOSE 3001"]
    end

    B1 --> B2 --> B3 --> B4
    F1 --> F2
```

---

## P14-5: CI/CD Pipeline + Cloud Scaffolding

GitHub Actions CI runs on every push. Terraform provides the cloud infrastructure scaffold.

```mermaid
flowchart TD
    subgraph CI["GitHub Actions CI — NEW P14-5"]
        PUSH["git push"]
        subgraph Jobs["Parallel jobs"]
            J1["test-backend\n• unit tests\n• API tests\n• RAG tests\n• demo smoke test\n• evaluate.py"]
            J2["test-evaluation\n• CI threshold tests\n(needs: test-backend)"]
            J3["test-frontend\n• npm install\n• type-check"]
            J4["lint\n• ruff check"]
        end
        MERGE["Safe to merge ✓"]
    end

    PUSH --> J1 & J3 & J4
    J1 --> J2
    J2 & J3 & J4 --> MERGE

    style CI fill:#e8f5e9
```

```mermaid
flowchart LR
    subgraph Terraform["terraform/ — NEW P14-5"]
        TF_VARS["variables.tf\naws_region, environment\nbackend_cpu/memory\nfrontend_cpu/memory"]
        TF_MAIN["main.tf\naws_ecs_cluster\naws_ecr_repository.backend\naws_ecr_repository.frontend"]
    end

    subgraph AWS["AWS Cloud (scaffold)"]
        ECR_B["ECR: nova-enterprise-backend"]
        ECR_F["ECR: nova-enterprise-frontend"]
        ECS["ECS Cluster\nnova-enterprise-dev"]
    end

    TF_MAIN --> ECR_B & ECR_F & ECS

    note2["Not provisioned by default.\nScaffold ready for production path."]
    style note2 fill:#fff9c4
    style Terraform fill:#e8f5e9
```

---

## Final: Complete Deployment Architecture

```mermaid
flowchart TB
    subgraph Developer["Developer Workflow"]
        CODE["Code change"] --> GIT["git push"]
    end

    subgraph GHA["GitHub Actions"]
        GIT --> TEST["Run 271+ tests\n+ eval metrics\n+ type-check\n+ lint"]
        TEST -->|"all pass"| BUILD["docker build\nbackend + frontend images"]
        BUILD --> PUSH_ECR["docker push → ECR"]
    end

    subgraph AWS_Prod["AWS Production (Terraform scaffold)"]
        PUSH_ECR --> ECS_B["ECS Task: backend\n:8001"]
        PUSH_ECR --> ECS_F["ECS Task: frontend\n:3001"]
        ALB["Application\nLoad Balancer"] --> ECS_F
        ECS_F --> ECS_B
    end

    subgraph DataLayer["Data Layer"]
        ECS_B --> RDS["PostgreSQL (prod)"]
        ECS_B --> QDRANT["Qdrant Cloud (prod)"]
        ECS_B --> NEO4J["Neo4j Aura (prod)"]
        ECS_B --> REDIS["ElastiCache Redis (prod)"]
    end

    ANALYST["Analyst\nbrowser"] --> ALB

    note["Offline fallback: SQLite + in-memory\nstores are always available"]
    style note fill:#fff9c4
    style GHA fill:#e8f5e9
    style AWS_Prod fill:#e3f2fd
```

---

## Summary of What Phase 14 Added

| Before Phase 14 | After Phase 14 |
|----------------|----------------|
| No quality measurement | 6 metrics proven, CI-enforced |
| Works on one dev's machine | Same behaviour everywhere via Docker |
| Manual deployment | Automated via GitHub Actions + Terraform |
| "Trust me it works" | Test paper + quality gates prove it |

**Status:** Completed ✅
