# Phase 14 — Interview Q&A: Evaluation and Delivery

> All possible interview questions about Phase 14 (Evaluation and Delivery).

---

## Evaluation Questions (P14-1 to P14-3)

**Q1: What are the 6 evaluation metrics and what does each one measure?**

A:
1. **retrieval_relevance** — Did the system find at least one piece of evidence for each question? A score of 1.0 means every question got some evidence back. Threshold: ≥ 0.80.
2. **sql_correctness** — For questions that require SQL (e.g. "how many incidents?"), did the system actually use the SQL strategy? A wrong routing decision here means the answer came from the wrong source. Threshold: = 1.00.
3. **graph_correctness** — For questions about relationships (e.g. "who owns this service?"), did the system use graph traversal? Threshold: = 1.00.
4. **multi_hop** — For the complex canonical question, did the system break it into at least 3 sub-questions? Multi-hop reasoning is what distinguishes a sophisticated retrieval system from a simple search. Threshold: ≥ 0.66.
5. **citation_support** — For every completed answer, was `citation_valid = True`? This checks that the citation verification node passed. Threshold: = 1.00.
6. **answer_grounding** — Does the final answer actually include a citation marker like [1]? An answer without any `[n]` marker is ungrounded — the AI gave an opinion rather than citing evidence. Threshold: ≥ 0.50.

---

**Q2: Why are the CI thresholds set BELOW the observed scores? Isn't that setting a low bar?**

A: This is intentional and important. The thresholds serve a specific purpose: **detecting regressions, not proving perfection**.

If we set the CI threshold at 1.00 for `retrieval_relevance` and the observed score is 1.00, then any small change in the system that drops the score to 0.99 would cause a CI failure — even though 0.99 is still excellent. This creates "flaky" CI that blocks developers on meaningless failures.

By setting the threshold at 0.80 (while observing 1.00), we get:
- **True failures** (a routing bug drops the score to 0.20) → CI fails → bug is caught
- **Minor fluctuations** (score moves from 1.00 to 0.95) → CI passes → no false alarm

CLAUDE.md explicitly says: "Do not raise [CI thresholds] to match the observed scores."

---

**Q3: Why is the evaluation script offline? Why not hit a real database?**

A: Three reasons:
1. **Speed**: Online calls to OpenAI/Anthropic add 1–5 seconds per sub-question. 6 eval cases × 4 sub-questions × 5 LLM calls = potentially 120 seconds. Offline mode runs in under 10 seconds.
2. **Cost**: Each LLM API call costs money. Running CI 20 times a day × 120 LLM calls would add up.
3. **Determinism**: The fake LLM returns predictable outputs, so the evaluation scores are stable. A flaky test caused by LLM randomness is worse than no test.

---

**Q4: What is the difference between `eval_cases.json` and the regular `tests/` folder?**

A: Regular tests in `tests/unit/`, `tests/api/`, and `tests/rag/` test **code correctness** — does this function return the right value? Does this API endpoint return 404 for a missing session?

The evaluation dataset tests **system quality** — does the full end-to-end pipeline produce a good answer to a real business question? It measures quality metrics rather than pass/fail assertions.

You need both: unit tests to prove the code is correct, evaluation metrics to prove the system produces good outcomes.

---

**Q5: What is `citation_valid` and how is it set?**

A: `citation_valid` is a boolean field on the research session set by the `verify_citations` node (Phase 10). That node checks whether every `[n]` marker in the final answer resolves to a real evidence item.

For example: if the answer says "...the Payments API had 3 incidents [4]..." and there are only 3 evidence items (ev-001 to ev-003), then `[4]` is an invalid citation and `citation_valid` becomes `False`.

In the evaluation, we report `citation_support` as the fraction of completed sessions where `citation_valid = True`.

---

## Docker Questions (P14-4)

**Q6: What is Docker and why is it used here?**

A: Docker packages an application with all its dependencies (Python, libraries, config files) into an image — a snapshot that runs identically anywhere. Without Docker, the backend works on a developer's laptop with Python 3.12 but might fail on a server with Python 3.9. With Docker, you define the environment in a Dockerfile and that environment is reproduced everywhere.

For this project, Docker solves:
- **Consistency**: "works on my machine" becomes irrelevant — the Docker image IS the machine
- **Isolation**: the backend Python process and the frontend Node process can't interfere
- **Deployment**: the same image pushed to ECR can be run in ECS with one command

---

**Q7: What is the difference between a Dockerfile and a docker-compose.yml?**

A:
- **Dockerfile** = instructions for building ONE container image. "Start with this base image, install these packages, copy this code." It produces an artifact (the image).
- **docker-compose.yml** = instructions for running MULTIPLE containers together. "Run the backend image, run the frontend image, connect them via this network, map these ports." It orchestrates the runtime.

Analogy: A Dockerfile is a recipe (how to make one dish). docker-compose.yml is a menu and table setting (how to serve all the dishes together as a meal).

---

**Q8: What is a Docker bridge network, and why is `nova-net` used?**

A: A Docker bridge network is a virtual private network that only the containers you define can join. `nova-net` is the bridge network created for NovaEnterprise.

Inside `nova-net`:
- The frontend container can reach the backend by its service name: `http://backend:8001`
- No need to know IP addresses — Docker resolves `backend` to the right container
- The network is isolated from other Docker networks on the same host

Without a named network, containers communicate via `localhost:port` on the host machine, which is messier and harder to reason about.

---

**Q9: What is the Docker health check and why does the frontend wait for it?**

A: The backend's health check is:
```
curl -f http://localhost:8001/health/ready
```
Docker runs this every 10 seconds. If it returns 200, the container is `healthy`. If it fails 5 times, the container is `unhealthy`.

The frontend is configured with `depends_on: backend: condition: service_healthy`. This means Docker Compose will not start the frontend container until the backend reports healthy.

Why? Because the frontend's first action is to contact the backend. If the backend isn't ready (still loading 70 document chunks and building the graph), the frontend would show errors on startup. The health gate prevents a race condition.

---

**Q10: Why use a multi-stage Dockerfile for the frontend but not the backend?**

A: A multi-stage build has a "builder" stage and a "runner" stage. The builder stage installs all dev tools and runs the build (e.g. `npm run build`). The runner stage gets only the compiled output — not the dev tools, not the source code.

For the **frontend**: the Next.js build step produces a `standalone` folder. The dev dependencies (TypeScript compiler, ESLint, etc.) are ~300MB. The standalone output is ~30MB. Dropping the dev tools saves ~90% of image size.

For the **backend**: Python doesn't have a "build" step that removes the source. The source code IS what runs. So a multi-stage build wouldn't save much. A single stage is simpler.

---

**Q11: What is a Docker volume and why does `nova-data` use one?**

A: A Docker volume is persistent storage that survives container restarts. When a container is stopped and started, its filesystem is reset to the image state — any data written during the run is lost. Volumes are mounted into the container at a specific path and their data persists.

`nova-data` is mounted at `/app/data/`. This is where `enterprise.db` (SQLite) and `memory.db` (long-term memory) are written. Without the volume, every time the container restarted, all research sessions and seeded data would be lost.

---

## Terraform Questions (P14-5)

**Q12: What is Terraform and why use it instead of clicking through the AWS console?**

A: Terraform is Infrastructure as Code (IaC) — you describe your cloud infrastructure in `.tf` files, and Terraform creates/updates/destroys it. The benefit over manual console clicks:

1. **Reproducibility**: run `terraform apply` on a new AWS account and get the exact same infrastructure
2. **Version control**: infrastructure changes are reviewed in pull requests just like code changes
3. **Auditability**: the git history shows who changed what and when
4. **Rollback**: if a change breaks something, you can apply the previous `.tf` state

The scaffold defines the ECS cluster, ECR repositories for both Docker images, and the variables for CPU/memory allocation.

---

**Q13: What is ECS and ECR and how do they relate?**

A:
- **ECR (Elastic Container Registry)** = AWS's private Docker Hub. You push your built Docker images to ECR. The backend image goes to `nova-enterprise-backend`, the frontend to `nova-enterprise-frontend`.
- **ECS (Elastic Container Service)** = AWS's service for running Docker containers in the cloud. You tell ECS which ECR image to run, how much CPU/memory to give it, and ECS manages starting, stopping, and scaling the containers.

Relationship: ECR stores images, ECS runs them. `docker push → ECR → ECS pulls → containers running`.

---

**Q14: What is GitHub Actions and how does the CI workflow work?**

A: GitHub Actions is GitHub's built-in automation system. You define workflows as YAML files in `.github/workflows/`. The workflow triggers on specific events (push, PR) and runs jobs on GitHub's hosted virtual machines (Ubuntu, Windows, macOS).

The NovaEnterprise CI workflow has 4 parallel jobs:
1. `test-backend`: runs all pytest tests + demo + evaluation
2. `test-evaluation`: runs evaluation CI thresholds (waits for test-backend)
3. `test-frontend`: type-checks the Next.js code
4. `lint`: runs ruff on Python code

All jobs run with `LLM_PROVIDER=fake` — no API keys needed, no network calls.

---

**Q15: What does `PYTHONPATH=.` do in the CI environment?**

A: `PYTHONPATH=.` tells Python to include the current directory in its module search path. This allows `import backend.app.main` to work when running from the project root, without installing the package. It's equivalent to what `make test` does locally.

Without `PYTHONPATH=.`, CI would fail with `ModuleNotFoundError: No module named 'backend'`.

---

**Q16: What is the `.dockerignore` file and what does it exclude?**

A: `.dockerignore` works like `.gitignore` but for Docker builds. When you run `docker build`, Docker sends the entire build context to the Docker daemon. Without `.dockerignore`, it would send everything — including the `.venv` folder (hundreds of MB), the `node_modules` folder, the `.git` history, and test files.

The `.dockerignore` excludes:
- `.venv/` and `node_modules/` — dependencies installed inside the image, not needed in the build context
- `.git/` — version history is irrelevant inside a container
- `data/` and `*.db` — runtime data should not be baked into the image
- `internal/` and `tests/` — documentation and tests are not needed at runtime

This keeps the Docker build fast and the final image small.

---

**Q17: What would you need to do to switch from `fake` LLM to a real OpenAI LLM in the Docker setup?**

A: Set an environment variable without rebuilding the image:

```bash
LLM_PROVIDER=openai \
OPENAI_API_KEY=sk-... \
docker compose up
```

The `docker-compose.yml` passes `LLM_PROVIDER` from the shell environment into the backend container. The backend's `get_llm()` factory reads `LLM_PROVIDER` from `Settings` and returns the OpenAI client. No code change, no image rebuild — just an environment variable swap.

This is the value of the `get_llm()` abstraction from Phase 5: the deployment mechanism is decoupled from the LLM provider choice.

---

**Q18: If the evaluation metrics show a drop in `graph_correctness` from 1.00 to 0.00, what are the first things you would investigate?**

A:
1. **Check the routing rules** in `agents/rules.py` → `apply_routing_rules()`. A graph question must have relationship keywords to trigger the graph override. Were those keywords accidentally removed or changed?
2. **Check the graph agent** in `agents/nodes/graph_agent.py`. If the agent returns no results, the graph traversals may be failing silently.
3. **Check the seed data** — run `make seed-graph`. If the graph store is empty (e.g. the script wasn't run), all graph traversals return nothing → graph strategy is "used" but produces no evidence → the routing metric can still pass but `graph_correctness` might not.
4. **Check the evaluation case** — `eval-004` (Identity Service ownership) is the main `graph_vector` case. If its `strategies_used` list doesn't contain `"graph"`, that's the failing case.
5. **Run the specific test** — `pytest tests/unit/test_rules.py -k graph` to isolate the routing rule.
