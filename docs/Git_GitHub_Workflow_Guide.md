# Git & GitHub Workflow Guide

**NovaEnterprise — Knowledge & Decision Intelligence Platform**

*Version 1.0 | Last updated: November 14, 2026*

|  |  |
|---|---|
| Audience | Contributors: backend, RAG, agents, frontend, and QA |
| Repository | https://github.com/anulsasidharan/NovaEnterprise.git |
| GitHub account | anulsasidharan |
| Default integration branch | development |
| Long-lived branches | development, testing, main |
| Task tracker | TASKS.md — one `feature/<name>` branch per sub-task |

This guide is how code moves for NovaEnterprise. Feature work branches from `development` and merges back through a pull request. `testing` and `main` are promotion branches for staging and production. Follow it so `main` stays releasable and every sub-task in TASKS.md has one reviewable branch.

---

## Contents

1. Branch model at a glance
2. Before you start
3. First-time setup
4. Daily workflow (feature → development)
5. Pull requests
6. Promoting code: development → testing → main
7. Branch naming
8. NovaEnterprise checks before you open a PR
9. Quick reference
10. Questions

---

## 1. Branch model at a glance

Three long-lived branches. Day-to-day work targets `development` only. Do not recreate them per feature.

| Branch | Purpose | Who merges here | What it represents |
|--------|---------|-----------------|-------------------|
| `development` | Integration branch for active work | Contributors, via PR from `feature/*` or `bugfix/*` | Dev / integration. Not a production deploy. |
| `testing` | QA and staging validation | Release owner | Staging. Apply still needs a reviewed plan. |
| `main` | Code that is allowed to ship | Release owner | Production candidate. A merge is not itself a deploy. |

**Rules**

- Create every feature branch from an up-to-date `development`.
- Open every feature pull request into `development`. Do not open it into `testing` or `main`.
- Do not push commits directly to `development`, `testing`, or `main`.
- Do not stack a feature branch on another feature branch. If TASKS.md names a predecessor, merge that predecessor first.
- One sub-task in TASKS.md is one branch, one pull request, and one status change to `Completed ✅` after merge.
- A merge to `main` does not mean the environment is deployed.

---

## 2. Before you start

### Access

- Use the GitHub account that owns the repository. Collaborators need write access before they can push.
- Turn on two-factor authentication on the GitHub account.
- Prefer HTTPS with GitHub CLI, or SSH if you already have a key on the account. Do not put tokens in the repo.

### Tools to install

| Tool | Version | Notes |
|------|---------|-------|
| Git | 2.40+ | Git for Windows includes Git Bash. PowerShell is used on Windows. |
| GitHub CLI (`gh`) | Latest | Recommended for pull requests from the terminal. |
| Python | 3.12 | Backend, agents, RAG, and pytest. Use `.venv\Scripts\python.exe` on Windows. |
| Node.js | 22 | Next.js 15 frontend. |
| Docker | Current | Optional for Compose stack: frontend, backend, Redis, Qdrant. |
| Editor | VS Code or Cursor | Python, TypeScript, and Docker extensions. |

**Verify:**

```
git --version
gh --version
python --version
node --version
docker --version
```

### Read first

Read these before the first feature branch. `CLAUDE.md` wins if another file disagrees with it.

| Document | Why |
|----------|-----|
| `CLAUDE.md` | Specification: layers, domain, tools, workflow, and what must never happen. |
| `TASKS.md` | The sub-task you are doing, its `feature/<name>` branch, and `Pending ❌` or `Completed ✅`. |
| `docs/01-prd.md` | Functional requirements F1–F17 and non-functional requirements. |
| `docs/02-hld.md` | Architecture, component diagrams, and design decisions. |
| `docs/API_CONTRACT.md` | Route and payload shapes. Keep it aligned with schemas when a route changes. |
| `docs/FRONTEND_ASSUMPTIONS.md` | What the frontend expects from the API. |

---

## 3. First-time setup

### Configure your identity (once per machine)

Use the same email as the GitHub account so commits attach to the profile.

```bash
git config --global user.name "Your Full Name"
git config --global user.email "you@example.com"
```

### Seed the empty remote

From the project directory. Skip `git init` if the folder is already a repository.

```bash
git checkout main
git remote add origin https://github.com/anulsasidharan/NovaEnterprise.git
git push -u origin main
git checkout -b development
git push -u origin development
git checkout main
git checkout -b testing
git push -u origin testing
git checkout development
```

Before that first commit, `git status` must not list any of these:

- `.env`, credentials, or any real API key
- `data/`, `*.db`, `*.sqlite`, or checkpoints
- `qdrant_storage/`, `neo4j_data/`, or `uploads/`
- Terraform secrets or service-role keys

### Clone, after the remote has commits

```bash
git clone https://github.com/anulsasidharan/NovaEnterprise.git
cd NovaEnterprise
git fetch origin
git checkout development
git pull origin development
```

Optional GitHub CLI login:

```bash
gh auth login
```

### Local runtime setup

```bash
# Windows
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
$env:PYTHONPATH = "backend"
$env:PYTHONIOENCODING = "utf-8"
Copy-Item .env.example .env

# Linux / macOS
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

The offline defaults (`LLM_PROVIDER=fake`, `VECTOR_STORE=memory`, `GRAPH_STORE=memory`, `USE_FAKE_REDIS=true`) are set in `.env.example`. Tests must pass with no API key. `get_settings()` is cached — restart the backend after editing `.env`.

---

## 4. Daily workflow (feature → development)

Use this cycle for every row in TASKS.md. Sub-tasks in the same phase that do not share files can be open at the same time. Do not start a sub-task whose predecessor is still open.

### Step 1 — Sync development

```bash
git checkout development
git pull origin development
```

### Step 2 — Create the feature branch

Copy the branch name from the TASKS.md row exactly.

```bash
git checkout -b feature/backend-config-logging
```

Examples from the tracker:

- `feature/backend-config-logging` — P1-1 settings and JSON logging
- `feature/sqlalchemy-models` — P2-1 SQLAlchemy models
- `feature/jwt-rbac` — P3-1 JWT auth and RBAC
- `feature/rag-hybrid-retriever` — P6-4 hybrid retrieval
- `feature/agent-rules` — P9-1 deterministic rules
- `feature/graph-wiring` — P11-2 LangGraph wiring
- `feature/frontend-research-pages` — P13-4 search and research pages

### Step 3 — Implement and commit

Keep commits small. One logical change per commit. Present tense. A scope helps.

```bash
git add backend/app/core/config.py backend/app/core/logging.py
git commit -m "feat(core): add Settings and JSON structured logging with request-id"
```

Message prefixes: `feat`, `fix`, `docs`, `test`, `chore`, `infra`.

**Examples:**

- `feat(rag): add hybrid retriever with BM25, semantic search, and RRF reranking`
- `feat(agents): add deterministic routing rules for graph and SQL strategies`
- `fix(guardrails): flag vendor-note prompt injection without obeying it`
- `test(canonical): assert canonical question produces 4 sub-questions and graph strategy`
- `docs: update API_CONTRACT.md with research session polling shape`

Name the requirement in the test docstring (F1–F17). Stay inside one layer from CLAUDE.md section 2. Deterministic rules stay in `agents/rules.py` — do not replace them with prompt tweaks.

### Step 4 — Push and open a pull request

```bash
git push -u origin feature/backend-config-logging
```

Via GitHub CLI:

```bash
gh pr create \
  --base development \
  --head feature/backend-config-logging \
  --title "feat(core): add Settings and JSON structured logging" \
  --body "## Summary
- Add offline Settings via pydantic-settings with lru_cache.
- Add JSON structured logging with request-id on every line.

## Related task
- TASKS.md: P1-1

## Test plan
- [ ] make test passes offline
- [ ] make lint passes
- [ ] No .env or secrets in the diff"
```

### Step 5 — Address review

```bash
git add backend/app/core/logging.py
git commit -m "fix(core): include workflow_id on log lines per review"
git push
```

The open pull request updates automatically. Re-request review when comments are addressed. Do not open a second pull request for the same sub-task.

### Step 6 — After the merge

```bash
git checkout development
git pull origin development
git branch -d feature/backend-config-logging
git fetch --prune
```

Set that TASKS.md row to `Completed ✅` in the same PR or a follow-up docs commit. Delete the remote feature branch when GitHub offers it.

---

## 5. Pull requests

### Target branch

| Your branch | Pull request base |
|-------------|------------------|
| `feature/*` | `development` |
| `bugfix/*` | `development` |
| `hotfix/*` | `main`, then backport to `development` and `testing` |
| `development` (promotion) | `testing` |
| `testing` (promotion) | `main` |

### Title format

- `feat(rag): add hybrid retriever — BM25 + semantic + RRF`
- `feat(agents): route graph questions to Cypher traversal, never vector-only`
- `fix(auth): return 403 when a viewer calls POST /api/v1/research`
- `test(canonical): assert 4 sub-questions and 3 strategies on canonical question`
- `docs: add API_CONTRACT.md and FRONTEND_ASSUMPTIONS.md`

### Description template

```
## Summary
- What changed and why (1–3 bullets)

## Related task
- TASKS.md: P4-2 · Browse and Contract API
- Requirements: F1, F3

## Test plan
- [ ] make test (offline, no API key)
- [ ] make demo — canonical question shows complexity:complex, 4 sub-questions
- [ ] make lint
- [ ] Viewer token receives 403 on POST /api/v1/research
- [ ] No .env, database file, or secret in the diff

## Screenshots / notes
- UI changes only. State what could not be verified.
```

### Before requesting review

- `development` is merged into the feature branch if it moved during your work:
  `git checkout feature/... ; git merge origin/development`
- `make test` passes offline. `make lint` passes.
- A frontend change also runs `npm run lint` and `npm run typecheck` from `frontend/`.
- A route or payload change updates `docs/API_CONTRACT.md` and `docs/FRONTEND_ASSUMPTIONS.md`.
- A schema change adds a new migration file and updates the model — applied migrations are not edited.
- The diff contains no `.env`, `data/`, `*.db`, `qdrant_storage/`, or secrets.

### After merge

- Delete the remote feature branch.
- Pull `development` before starting the next sub-task.
- Do not start a sub-task whose predecessor is still open.

---

## 6. Promoting code: development → testing → main

Promotion is a pull request between long-lived branches. It is not a feature branch. Feature authors do not merge into `testing` or `main`.

### development → testing

When `development` is stable for the phase exit criteria and the team wants a staging candidate.

```bash
git checkout testing
git pull origin testing
# Pull request: base testing, compare development
```

**Checklist**

- CI on `development` is green.
- `make test` and `make demo` pass locally.
- `make demo` output: `strategies_used = graph, sql, vector`, `corrective_rounds = 0`.
- Migrations are additive and backward compatible.
- No secret is in the tree.

### testing → main

When staging behavior is accepted and a production candidate is intended. Merging `main` does not deploy.

```bash
# Pull request: base main, compare testing
```

**Checklist**

- QA notes for the phase demo are written.
- Evaluation metrics meet CI thresholds (retrieval_relevance ≥ 0.80, sql_correctness = 1.00, etc.).
- Rollback is the previous git SHA. Image tags equal the git SHA once images exist.

### Who does what

| Action | Owner |
|--------|-------|
| Feature or bugfix PR into `development` | The contributor doing the TASKS.md row |
| `development → testing` | Release owner |
| `testing → main` | Release owner |
| `hotfix/*` from `main` | Release owner, then backport to `development` and `testing` |

---

## 7. Branch naming

| Pattern | Use | Create from | Merge into |
|---------|-----|-------------|-----------|
| `feature/<name>` | One TASKS.md sub-task | `development` | `development` |
| `bugfix/<name>` | A fix that is not a tracker row | `development` | `development` |
| `hotfix/<name>` | Urgent fix to released code | `main` | `main`, then backport |

**Naming rules**

- Lowercase words separated by hyphens: `feature/rag-hybrid-retriever`.
- Use the branch string from TASKS.md when the row already has one.
- Do not use `feature/fix-bug-2`, `feature/wip`, or a person's name.
- A hotfix name says the fault: `hotfix/viewer-can-start-research`.

---

## 8. NovaEnterprise checks before you open a PR

Run only the checks that exist for the phase you are in. Do not claim a later checkpoint.

| Check | Command | When |
|-------|---------|------|
| Backend tests | `make test` | Every phase, once the harness exists. Offline, no API key. |
| Lint | `make lint` | Python changes. |
| Frontend | `npm run lint` and `npm run typecheck` | Files under `frontend/`. |
| Canonical demo | `make demo` | Once the workflow exists. Must show 4 sub-questions, `strategies_used = graph, sql, vector`. |
| Simple question | `make demo QUESTION="What is our data retention policy?"` | Once the workflow exists. Must show `complexity:simple` and `strategies_used = [vector]`. |
| Evaluation | `.venv/Scripts/python.exe -m tests.evaluation.evaluate` | Phase 14 and promotion PRs to `main`. |

**Behavior that must remain true across all PRs**

- A `viewer` receives `403` on `POST /api/v1/research`.
- `sample_data/documents/vendor-note-processor-update.md` is flagged as a prompt injection — never obeyed.
- Relationship questions are never routed to `vector`-only retrieval.
- The corrective loop stops after `MAX_CORRECTIVE_ROUNDS` (default 1).
- SQL queries pass `validate_sql()` before execution.
- `/health/ready` reports `degraded` — not a crash — when a backing store is unreachable.
- Every response carries `X-Request-ID`.

---

## 9. Quick reference

```bash
# Start a feature
git checkout development
git pull origin development
git checkout -b feature/my-task

# Work, commit, push
git add <files>
git commit -m "feat(scope): short description"
git push -u origin feature/my-task

# Open a PR (GitHub CLI)
gh pr create --base development --head feature/my-task

# After review and merge
git checkout development
git pull origin development
git branch -d feature/my-task
git fetch --prune
```

Promotion (release owner only):

```
development  --PR-->  testing  --PR-->  main
```

`main` is the production candidate. Deploy is a separate, reviewed action. Nothing is deployed until that action runs.

---

## 10. Questions

- **Branch and release policy:** this guide and the repository admin.
- **Which sub-task to pick:** TASKS.md. Respect the `Depends on` line for each phase.
- **Spec, layers, and safety rules:** CLAUDE.md.
- **Architecture:** `docs/02-hld.md`.

If the shape of a change is unclear, open a draft pull request into `development` early.

---

*End of document*
