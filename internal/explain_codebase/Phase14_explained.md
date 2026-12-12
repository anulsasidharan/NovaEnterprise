# Phase 14 — Evaluation and Delivery: Plain-English Explanation

> **Audience:** Interview boards and recruiters with no technical background.
> **Goal:** Explain what was built in Phase 14 and *why* it matters.

---

## Where We Left Off

After Phase 13, the platform was functionally complete:
- Analysts could ask questions and get cited, verified answers
- A beautiful web interface let users search, view sessions, and browse the knowledge graph
- The backend ran the full 13-node research pipeline

What was still missing: **proof that the system works correctly, and a way to deploy it reliably**. Phase 14 adds the quality measurement system and the deployment infrastructure.

---

## The Big Idea: Quality Gates + Shipping Container

Phase 14 has two equally important missions:

1. **Measure quality** — does the system produce the right answers with the right strategies?
2. **Package for deployment** — how do we ship this to a real server or the cloud?

Think of it this way: a car manufacturer builds the car (Phases 1–13), then runs it through a quality inspection line and prepares it for the showroom (Phase 14).

---

## Part 1 — Evaluation (P14-1, P14-2, P14-3)

### P14-1: The Evaluation Test Paper (eval_cases.json)

We created a **test paper with 6 known questions and expected answers**.

| Question | Type | What we're testing |
|----------|------|-------------------|
| Canonical 4-part question (Payments API) | canonical | Full pipeline — all 3 retrieval strategies |
| "What is our data retention policy?" | simple | Simple path — vector only, 1 sub-question |
| "Which incidents affected enterprise customers in Q3?" | sql_graph | SQL + graph combined |
| "Who owns the Identity Service?" | graph_vector | Graph traversal + document search |
| "What ADRs prevented Payments API failures?" | hybrid | Hybrid retrieval |
| "How many incidents occurred last quarter?" | sql | SQL aggregation |

**Simple analogy:** A school exam where we know the right answers in advance and use them to grade the student (the system).

---

### P14-2: The Six Measurement Metrics (evaluate.py)

The evaluation script runs all 6 test questions through the full research pipeline and measures 6 quality scores:

| Metric | What it measures | Passing bar |
|--------|-----------------|-------------|
| **Retrieval Relevance** | Did the system find at least one piece of evidence? | ≥ 80% of questions |
| **SQL Correctness** | Did SQL questions use the SQL strategy? | 100% |
| **Graph Correctness** | Did graph questions use the graph strategy? | 100% |
| **Multi-Hop** | Did complex questions get broken into 3+ sub-questions? | ≥ 66% |
| **Citation Support** | Did every completed answer have valid citations? | 100% |
| **Answer Grounding** | Did the answer actually reference its evidence (e.g. [1])? | ≥ 50% |

**Simple analogy:** Think of these 6 metrics as a school report card. Each subject has its own grade and passing mark.

---

### P14-3: The Automatic Quality Gate (CI thresholds)

Here is the most important design decision in Phase 14:

> **The CI thresholds are set BELOW the scores we actually observe.**

Why would you deliberately set the bar lower than what the system achieves?

**Because the goal is to detect REGRESSIONS, not to prove perfection.**

If the system scores 1.00 on SQL correctness today, we set the CI threshold at 0.50. This means:
- If someone accidentally breaks SQL routing tomorrow, the score drops to 0.0 → test FAILS → we know something broke
- If the system scores 0.8 (which is still good), the test PASSES → no false alarms

**Simple analogy:** A smoke alarm that goes off when there is actual fire, not every time someone cooks. Setting the threshold too high would cause constant false alarms (the CI "alarm" goes off even when nothing is really wrong).

---

## Part 2 — Deployment Infrastructure (P14-4, P14-5)

### P14-4: Docker Containers

**What is Docker?**
Docker packages an application and all its dependencies into a single self-contained "shipping container". The container runs the same way on any computer — your laptop, a colleague's machine, or a cloud server.

**What was built:**

**Backend Dockerfile** — Instructions for building the Python/FastAPI container:
```
"Start with Python 3.12, install our libraries, copy the code, run the server on port 8001"
```

**Frontend Dockerfile** — Instructions for building the Next.js container:
```
"Start with Node.js, install dependencies, build the React app, serve it on port 3001"
```

**docker-compose.yml** — The orchestration manifest that runs BOTH containers together:

```
backend (port 8001) ←── nova-net network ───→ frontend (port 3001)
                              │
                         optional Redis (production profile)
```

**Key features of the Compose setup:**
- The frontend waits for the backend to be healthy before starting
- The backend has a health check: it pings `/health/ready` every 10 seconds
- Persistent data (the SQLite database) is stored in a Docker volume (survives container restarts)
- Environment variables are passed in (so you can switch from `fake` LLM to a real one without rebuilding)

**Simple analogy:** Docker is like a lunchbox that contains everything needed for a meal. You don't need a kitchen — just open the lunchbox and eat. docker-compose is the meal plan that says "open lunchbox A first (backend), then open lunchbox B (frontend)".

---

### P14-5: Terraform + GitHub Actions

**What is Terraform?**
Terraform is a tool for describing cloud infrastructure as code. Instead of clicking through AWS or Google Cloud's web interface, you write a text file that says "create these servers, these databases, these networks" — and Terraform makes it happen.

**What was scaffolded:**
- An ECS Cluster (the cloud environment that runs Docker containers)
- Two ECR repositories (private container registries — like DockerHub but for your company)
- Variables for CPU, memory, environment name

**Important:** This is a **scaffold** — the blueprint is ready but not yet provisioned. It's like having architectural drawings for a building before construction begins.

---

**What is GitHub Actions?**
GitHub Actions is the **automated robot** that runs every time code is pushed. It's the continuous integration (CI) system.

**What the CI pipeline does:**
```
Developer pushes code
      │
      ▼
GitHub Actions kicks off automatically
      │
      ├── Run 200+ backend tests (unit, API, RAG)
      ├── Run the demo (smoke test)
      ├── Run the 6 evaluation metrics
      ├── Type-check the frontend
      └── Lint the Python code
      │
      ▼
If everything passes → code is safe to merge
If anything fails → developer is notified
```

**Simple analogy:** GitHub Actions is like a quality inspector who automatically checks every product coming off the assembly line. Nothing ships until it passes inspection.

---

## The Complete Delivery Picture

```
Developer writes code
      │
      ▼
git push to GitHub
      │
      ▼
GitHub Actions CI runs automatically:
  ├─ Python tests (271+ tests offline)
  ├─ Evaluation metrics (6 quality gates)
  └─ Frontend type-check
      │
      ▼ (if all pass)
Docker images built:
  ├─ backend image → ECR (AWS container registry)
  └─ frontend image → ECR
      │
      ▼
Deployment to ECS (AWS cloud):
  ├─ backend container (:8001) → runs the FastAPI + LangGraph workflow
  └─ frontend container (:3001) → serves the Next.js research console
      │
      ▼
Analyst uses the platform in their browser
```

---

## Why This Matters for the Business

| Without Phase 14 | With Phase 14 |
|-----------------|---------------|
| "We think it works, probably" | Proven to work: 6 measured quality metrics |
| Each developer sets it up differently | Identical setup anywhere via Docker |
| Broken code can be merged silently | CI fails immediately when something breaks |
| Deployment is a manual, error-prone process | One command: `docker compose up` |
| Cloud infrastructure exists only in someone's memory | Infrastructure as code: repeatable, reviewable |

---

## The One-Sentence Summary

> Phase 14 proves the system works (evaluation metrics + CI thresholds), packages it for consistent deployment (Docker containers + Compose), and lays the cloud infrastructure blueprint (Terraform + GitHub Actions CI).

**Status:** Completed ✅
