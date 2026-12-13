# NovaEnterprise Intelligence Platform — Deployment Guide

This guide takes you from a fresh checkout to:

1. a local development environment managed with **uv**,
2. the full stack running locally with **Docker Compose** (offline, or with real API keys), and
3. a deployment on **Google Cloud Platform** (Cloud Run) using **Terraform**.

Sections 1–4 work today. Section 5 (GCP) depends on four fixes listed in
[5.1](#51-required-project-fixes-before-the-first-gcp-deploy). They are not applied yet, so a GCP deploy
will fail or be insecure until they are made. [Section 6](#6-known-issues) lists the open application bugs.

---

## Contents

1. [Prerequisites](#1-prerequisites)
2. [Local setup with uv](#2-local-setup-with-uv)
3. [Configuration: environment variables and API keys](#3-configuration-environment-variables-and-api-keys)
4. [Run locally with Docker Compose](#4-run-locally-with-docker-compose)
5. [Deploy to GCP with Terraform](#5-deploy-to-gcp-with-terraform)
6. [Known issues](#6-known-issues)
7. [Troubleshooting](#7-troubleshooting)

---

## 1. Prerequisites

| Tool | Needed for | Install / check |
|---|---|---|
| uv | Python environment, dependencies, tests | `uv --version` (https://docs.astral.sh/uv/) |
| Docker Desktop | Docker Compose, building images | `docker --version` |
| GNU make (optional) | `make` shortcuts | Git Bash on Windows |
| Node.js + npm (optional) | Running the frontend outside Docker | `node --version` |
| Terraform ≥ 1.6 | GCP deployment | `terraform version` |
| Google Cloud SDK | GCP deployment | `winget install Google.CloudSDK`, then `gcloud --version` |
| Git Bash | The deployment scripts in `deployment/scripts/` are bash | Comes with Git for Windows |

---

## 2. Local setup with uv

The project is a uv-managed application:

| File | Role |
|---|---|
| `pyproject.toml` | Declares dependencies (`[project].dependencies`) and dev tools (`[dependency-groups].dev`: pytest, pytest-asyncio, ruff) |
| `uv.lock` | Exact pinned versions. Commit it. |
| `.python-version` | Python 3.12 |
| `requirements.txt` | **Generated** from `uv.lock` for pip-only tooling (shared CI matrix, pip-audit). Do not edit by hand. |

### First-time setup

```bash
uv sync                    # creates .venv from uv.lock (or: make setup, which also copies .env.example -> .env)
```

### Everyday commands

```bash
uv run pytest -q           # tests (offline, no keys needed)
uv run ruff check .        # lint
uv run uvicorn app.main:app --reload --port 8001 --app-dir backend   # or: make backend
```

### Changing dependencies

```bash
uv add <package>           # runtime dependency
uv add --dev <package>     # dev-only tool
uv remove <package>
make lock                  # re-locks and regenerates requirements.txt
```

`make lock` runs:

```bash
uv lock
uv export --format requirements-txt --no-hashes --all-groups --no-emit-project -o requirements.txt
```

### Docker image

`backend/Dockerfile` installs dependencies with `uv sync --frozen --no-dev` from `uv.lock`. The build fails if
the lockfile is out of date with `pyproject.toml`, so run `uv lock` after editing dependencies.

---

## 3. Configuration: environment variables and API keys

All backend settings are read by `backend/app/core/config.py` from environment variables or a `.env` file
in the project root. `.env` is excluded from git and from the Docker image. Never commit it.

### 3.1 What you need

**Required for real AI answers**

| Variable | Purpose |
|---|---|
| `LLM_PROVIDER` | `openai` · `anthropic` · `gemini` · `groq` · `openrouter` · `euri` · `openai_compatible` · `fake` |
| `LLM_API_KEY` | Key for that provider |
| `LLM_MODEL` | Optional. Empty uses the provider default (table below) |
| `EMBEDDING_PROVIDER` | `openai` · `gemini` · `openrouter` · `euri` · `openai_compatible` · `fake` |
| `EMBEDDING_API_KEY` | Optional. Empty reuses `LLM_API_KEY` |
| `EMBEDDING_MODEL` | Optional. Empty uses the provider default |

Default models when `LLM_MODEL` is empty:

| Provider | Default chat model | Default embedding model | Key from |
|---|---|---|---|
| `openai` | `gpt-4o-mini` | `text-embedding-3-small` | platform.openai.com |
| `anthropic` | `claude-sonnet-5` | none (no embeddings) | console.anthropic.com (see [issue 6.2](#62-llm_provideranthropic-fails)) |
| `gemini` | `gemini-2.5-flash` | `models/text-embedding-004` | aistudio.google.com |
| `groq` | `llama-3.3-70b-versatile` | none (no embeddings) | console.groq.com |
| `openrouter` | `openai/gpt-4o-mini` | `openai/text-embedding-3-small` | openrouter.ai |
| `euri` | `gpt-4.1-mini` | `text-embedding-3-small` | Euron |
| `openai_compatible` | `gpt-4o-mini` | `text-embedding-3-small` | your gateway (also set `LLM_BASE_URL`) |

> Anthropic and Groq do not offer embeddings. If you use one of them for `LLM_PROVIDER`, choose a different
> `EMBEDDING_PROVIDER` and set `EMBEDDING_API_KEY` to that provider's key.

**Strongly recommended**

| Variable | Purpose |
|---|---|
| `JWT_SECRET` | Signs login tokens. Use a random string of 32+ characters |
| `DEMO_MODE` | Keep `true` (see 3.3) |

**Optional**

| Variable(s) | Purpose |
|---|---|
| `LANGCHAIN_TRACING_V2=true`, `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT` | LangSmith tracing |
| `DATABASE_URL` | SQLite by default. Supabase: `postgresql+asyncpg://...` |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET` | Supabase Auth / Postgres |
| `NEO4J_PASSWORD` | Defaults to `password` |
| `HYBRID_ALPHA`, `TOP_K`, `MAX_SUBQUESTIONS`, … | Retrieval tuning (defaults are fine) |

### 3.2 Minimal `.env` (one OpenAI key for chat and embeddings)

```ini
DEMO_MODE=true
JWT_SECRET=<random string, 32+ characters>

LLM_PROVIDER=openai
LLM_API_KEY=sk-...
LLM_MODEL=gpt-4o-mini

EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIMENSIONS=1536

# optional
LANGCHAIN_TRACING_V2=false
LANGCHAIN_API_KEY=
```

For a fully offline run, leave `LLM_PROVIDER=fake` and `EMBEDDING_PROVIDER=fake`, or have no `.env` at all.

### 3.3 Things to know

- **`DEMO_MODE=true` does not force the fake model** when a key is set. It loads the sample data
  (customers, incidents, knowledge graph, documents) on startup and enables the demo login. With `false`,
  the database starts empty and the only way to log in is Supabase Auth.
- **A missing key falls back silently.** With `DEMO_MODE=true` and a provider set but no key, the app
  quietly uses the fake model. Check the backend logs for `falling back to 'fake'`.
- **`EMBEDDING_DIMENSIONS` only applies to the fake provider.** For real providers the vector size is
  measured from the model.
- **Frontend** (`frontend/.env.local`, only when running Next.js outside Docker): `NEXT_PUBLIC_API_URL`,
  `NEXT_PUBLIC_DEMO_MODE`, and optionally `NEXT_PUBLIC_SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_ANON_KEY`.
  Never put a service-role key there.

---

## 4. Run locally with Docker Compose

Compose runs five containers: **frontend**, **backend**, **redis**, **qdrant** and **neo4j**.

### 4.1 Start

```bash
docker compose up -d --build
docker compose ps          # all five should show (healthy)
```

| Service | URL |
|---|---|
| Frontend | http://localhost:3001 |
| Backend API docs | http://localhost:8001/docs |
| Backend readiness | http://localhost:8001/health/ready |
| Neo4j browser | http://localhost:7474 (user `neo4j`, password `password` or `NEO4J_PASSWORD`) |
| Qdrant dashboard | http://localhost:6335/dashboard |
| Redis | localhost:6380 |

Host ports can be changed with environment variables: `BACKEND_PORT`, `FRONTEND_PORT`, `REDIS_PORT`,
`QDRANT_PORT`, `NEO4J_HTTP_PORT`, `NEO4J_BOLT_PORT`.

### 4.2 How `.env` is used by Compose

- The backend reads `.env` through `env_file`, and Compose also substitutes values from it into
  `docker-compose.yml`.
- **Compose sets these itself, so changing them in `.env` has no effect under Docker:** `VECTOR_STORE`,
  `QDRANT_URL`, `GRAPH_STORE`, `NEO4J_URI`, `NEO4J_USER`, `REDIS_URL`, `CORS_ORIGINS`. They point the backend
  at the Compose containers and only matter when running `make backend` outside Docker.

### 4.3 Switching from fake to real keys

The Qdrant collection is created once, sized for the first embedding model used. The fake model makes
384-dimension vectors; OpenAI's `text-embedding-3-small` makes 1536. Switching providers therefore requires
wiping the stored data:

```bash
docker compose down -v     # -v deletes volumes: Qdrant, Neo4j, Redis and SQLite data
docker compose up -d       # sample data is re-seeded on startup
```

The same applies when changing `NEO4J_PASSWORD`, because Neo4j sets its password only on first start.

### 4.4 Verify

```bash
# PowerShell
$env:BASE_URL="http://localhost:8001"; $env:FRONTEND_URL="http://localhost:3001"
uv run python scripts/smoke_test.py
```

The smoke test checks health, all dependencies, the demo login, the graph, documents, a full research run
and the frontend. Expected today: **15 of 17 pass**. The two research checks fail because of
[issue 6.1](#61-research-runs-stay-on-running).

`/health/ready` reports which LLM provider is active and whether a key is configured.

### 4.5 Manage

```bash
docker compose logs -f backend
docker compose restart backend
docker compose up -d --force-recreate backend   # pick up .env changes
docker compose down                              # stop (keeps data)
docker compose down -v                           # stop and delete data
```

---

## 5. Deploy to GCP with Terraform

### Architecture

```text
Browser ──> Cloud Run: <name>-frontend (Next.js) ──> Cloud Run: <name>-backend (FastAPI + LangGraph)
                                                       ├─ Secret Manager (API keys, JWT secret, DB URL)
                                                       ├─ Artifact Registry (images)
                                                       ├─ Cloud Logging / Monitoring (uptime checks, alerts)
                                                       └─ optional: Memorystore Redis (via VPC connector),
                                                                    global HTTPS load balancer
External, optional: Supabase Postgres · Qdrant Cloud · Neo4j Aura
```

`<name>` is `<project_name>-<environment>`, which defaults to `novaintel-dev`.

Terraform files:

| Path | Contents |
|---|---|
| `deployment/gcp/main.tf` | APIs, networking, registry, secrets, Redis, Cloud Run services, load balancer, monitoring |
| `deployment/gcp/variables.tf` | All inputs (non-secret settings plus `sensitive` secrets) |
| `deployment/gcp/outputs.tf` | `application_url`, `backend_url`, `backend_health_url`, `artifact_registry`, … |
| `deployment/gcp/environments/<env>/terraform.tfvars.example` | Per-environment settings template |
| `deployment/gcp/environments/<env>/backend.hcl.example` | Remote state (GCS bucket) template |
| `deployment/scripts/*.sh` | `build_and_push`, `deploy`, `smoke_test`, `rollback`, `destroy` |

### 5.1 Required project fixes before the first GCP deploy

| # | Problem | Effect | Fix |
|---|---|---|---|
| 1 | The Terraform modules load from `../../../shared-infrastructure/terraform/gcp/modules/...`, a folder that is not in this project. A copy exists in the course repo `EuronCourse/agentic-ai-real-world-project-1/shared-infrastructure`, which this project was originally part of. | `terraform init` fails | Copy `shared-infrastructure/` into this project and change the module sources in `deployment/{aws,azure,gcp}/main.tf` to `../../shared-infrastructure/...` |
| 2 | `deployment/gcp/main.tf` sets `PORT = "8000"` in the backend environment. Cloud Run sets `PORT` itself and doesn't allow it as a custom variable. | Cloud Run rejects the backend service | Remove the `PORT` line. Cloud Run sets it from the container port. |
| 3 | The Cloud Run module sets `cpu_idle = true` (CPU only while a request is in progress). Research runs as a background task after the request returns. All backend data (SQLite plus in-memory vector, graph and Redis) lives inside each instance. | Research stalls, and with more than one instance a research job can't be found by later requests | For the backend, set CPU always on (`cpu_idle = false`) and `max_instances = 1` |
| 4 | An empty secret is stored as `CHANGE-ME`. The backend signs logins with `SUPABASE_JWT_SECRET` when it is set, otherwise `JWT_SECRET`. | Logins are signed with `CHANGE-ME` on a public URL, so anyone can forge them | Set both `jwt_secret` and `supabase_jwt_secret` (same random value), or treat `CHANGE-ME` as empty in `config.py` |

Fixes 1–3 change the Terraform. Fix 4 can be done just by setting variables (see 5.4).

### 5.2 One-time GCP setup

1. Create a GCP project with **billing enabled**. You need Owner or Editor on it.
2. Install and log in to the Google Cloud SDK:
   ```bash
   gcloud auth login                         # for gcloud and docker push
   gcloud auth application-default login     # credentials Terraform uses
   gcloud config set project <PROJECT_ID>    # deploy.sh / rollback.sh use the active project
   ```
3. Note your project number (needed for the frontend build in 5.5):
   ```bash
   gcloud projects describe <PROJECT_ID> --format="value(projectNumber)"
   ```
4. Optional, for teams or CI: remote state in a GCS bucket. Copy
   `deployment/gcp/environments/dev/backend.hcl.example` to `backend.hcl`, set `bucket` and `prefix`, and
   uncomment `backend "gcs" {}` in `deployment/gcp/versions.tf`. Without it, state is stored locally in
   `deployment/gcp/terraform.tfstate`, which is fine for a solo demo. Keep that file safe; it holds secret values.

### 5.3 Settings file

```bash
cp deployment/gcp/environments/dev/terraform.tfvars.example deployment/gcp/environments/dev/terraform.tfvars
```

Edit `terraform.tfvars` (it is git-ignored):

```hcl
project_name = "novaintel"
environment  = "dev"
project_id   = "<PROJECT_ID>"
region       = "us-central1"

enable_load_balancer = false   # use the *.run.app URLs
min_instances        = 0       # scale to zero
max_instances        = 1       # see fix 3

demo_mode          = true
llm_provider       = "openai"
llm_model          = "gpt-4o-mini"
embedding_provider = "openai"
vector_store       = "memory"
graph_store        = "memory"
enable_redis       = false
langchain_tracing  = false

# Plain (non-secret) extra backend settings:
extra_backend_env = {
  EMBEDDING_MODEL = "text-embedding-3-small"
}
```

`EMBEDDING_API_KEY` is not wired as a secret. With OpenAI (or any provider that does both chat and
embeddings) the embedding client reuses `LLM_API_KEY`.

### 5.4 Secrets

Pass secrets as `TF_VAR_*` environment variables, not in `terraform.tfvars`. **Set them before the first
apply.** The secrets module ignores later changes to secret values, so a key added after the first apply has
to be added with `gcloud` (see 5.8).

```bash
# Git Bash
export TF_VAR_llm_api_key="sk-..."
export TF_VAR_jwt_secret="$(openssl rand -hex 32)"
export TF_VAR_supabase_jwt_secret="$TF_VAR_jwt_secret"   # fix 4
# optional
export TF_VAR_langchain_api_key="..."
export TF_VAR_database_url="postgresql+asyncpg://..."     # Supabase; default is SQLite inside the container
export TF_VAR_neo4j_password="..."                         # only with graph_store = "neo4j"
export TF_VAR_qdrant_api_key="..."                         # only with vector_store = "qdrant"
```

Secret Manager secrets created (named `<name>-<KEY>`, e.g. `novaintel-dev-LLM-API-KEY`): `JWT_SECRET`,
`LLM_API_KEY`, `DATABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `LANGCHAIN_API_KEY`,
`QDRANT_API_KEY`, `NEO4J_PASSWORD`.

### 5.5 Deploy, step by step

Run these from the project root in **Git Bash**.

**Step 1 — Create the APIs and the image registry first.** The Cloud Run services need images to exist,
and the registry is created by the same Terraform, so this one-time step comes first.

```bash
terraform -chdir=deployment/gcp init
terraform -chdir=deployment/gcp apply \
  -var-file=environments/dev/terraform.tfvars \
  -target=google_project_service.apis -target=module.registry
```

**Step 2 — Build and push both images.** The frontend has the backend URL built in at build time. Cloud
Run URLs follow the pattern `https://<service>-<project-number>.<region>.run.app`:

```bash
export NEXT_PUBLIC_API_URL="https://novaintel-dev-backend-<PROJECT_NUMBER>.us-central1.run.app"
./deployment/scripts/build_and_push.sh gcp dev v1
```

The script logs Docker in to Artifact Registry, then builds `linux/amd64` images tagged `v1` and `latest`.
Outside a git repository the default tag is `local`, so pass an explicit tag.

**Step 3 — Plan and apply everything.**

```bash
./deployment/scripts/deploy.sh gcp dev v1                # shows the plan, asks before applying
./deployment/scripts/deploy.sh gcp dev v1 --plan-only    # only save the plan for review
```

After applying, the script runs `gcloud run deploy --image <registry>/<svc>:v1` for both services, because
Terraform deliberately ignores image changes.

**Step 4 — Verify.**

```bash
terraform -chdir=deployment/gcp output application_url     # open in the browser
terraform -chdir=deployment/gcp output backend_health_url
./deployment/scripts/smoke_test.sh gcp dev
```

### 5.6 Releasing a new version

```bash
./deployment/scripts/build_and_push.sh gcp dev v2
./deployment/scripts/deploy.sh gcp dev v2
```

### 5.7 Rollback and teardown

```bash
./deployment/scripts/rollback.sh gcp dev backend                    # previous revision
./deployment/scripts/rollback.sh gcp dev frontend <revision-name>   # a specific revision
./deployment/scripts/destroy.sh gcp dev                             # delete everything (needs terraform.tfvars)
```

Destroying `prod` also requires `I_REALLY_WANT_TO_DESTROY_PROD=yes`. External Supabase, Qdrant Cloud and
Neo4j Aura are never touched.

### 5.8 Updating a secret after the first apply

```bash
printf '%s' "sk-new-key" | gcloud secrets versions add novaintel-dev-LLM-API-KEY --data-file=-
gcloud run services update novaintel-dev-backend --region us-central1   # new revision reads "latest"
```

### 5.9 Cost (dev defaults)

| Item | Cost driver |
|---|---|
| Cloud Run | Scales to zero. With CPU always on (fix 3) you pay while an instance is running, including roughly 15 minutes after the last request |
| Secret Manager | 8 secrets, about $0.06 per secret per month |
| Artifact Registry | Image storage |
| Load balancer | Off by default (`enable_load_balancer = false`). Billed hourly when on |
| Memorystore Redis + VPC connector | Off by default (`enable_redis = false`). Billed hourly when on |
| LLM / embeddings | Your provider's usage. In-memory mode re-embeds the sample documents each time an instance starts |

### 5.10 What persists

With the defaults (SQLite, in-memory vector and graph stores, no Redis), each instance starts from the
sample data. **Uploaded documents and research history are lost when an instance restarts or scales to
zero.** For data that lasts, use the external managed services the Terraform already supports:

| Store | Variables |
|---|---|
| Supabase Postgres | `TF_VAR_database_url` (`postgresql+asyncpg://...`) |
| Qdrant Cloud | `vector_store = "qdrant"`, `qdrant_url`, `TF_VAR_qdrant_api_key` |
| Neo4j Aura | `graph_store = "neo4j"`, `neo4j_uri = "neo4j+s://..."`, `TF_VAR_neo4j_password` |
| Memorystore Redis | `enable_redis = true` |

---

## 6. Known issues

These are application bugs, not configuration problems. They affect local Docker and GCP alike.

### 6.1 Research runs stay on "running"

The sample incidents for the demo question are dated Q2 2026 (April–June). "Last quarter" is calculated from
today's date, so from Q4 2026 onwards the database search finds no incidents. The workflow then falls back to a
retry step, and saving its state fails with `Object of type Evidence is not JSON serializable`. Saving the
"failed" status hits the same error, so the session is never marked failed.

- **Effect:** the demo question (and any question that reaches the retry step) never finishes. 5 of 73 tests
  fail on dates outside Q3 2026.
- **Fix:** convert `Evidence` objects to plain data before saving, in `backend/app/services/research_service.py`.
  Also anchor the sample data or tests to a fixed date.

### 6.2 `LLM_PROVIDER=anthropic` fails

The app always sends `temperature=0.0`. Current Claude models reject requests that set temperature with a 400
error. `claude-sonnet-5` (the default) is a valid model ID; the current Sonnet is `claude-sonnet-5-5`.

- **Fix:** stop passing `temperature` for the Anthropic provider in `backend/app/core/llm.py`.

---

## 7. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Backend unhealthy, OpenAI `401 Incorrect API key provided: # empty …` | A setting in `.env` has no value, only a comment after `=` (`KEY=   # comment`). Compose reads the comment as the value. Leave such lines as just `KEY=` and put comments on their own line |
| Compose warns `The "xyz" variable is not set` | A value in `.env` contains `$`, which Compose treats as a variable. Put the value in single quotes (`JWT_SECRET='a$b'`) or write `$$` |
| Neo4j `Graph not found: <id>` | `NEO4J_DATABASE` names an Aura database but the backend is connected to the local container. For Aura set `NEO4J_URI`, `NEO4J_USER` (or `NEO4J_USERNAME`), `NEO4J_PASSWORD` and `NEO4J_DATABASE` in `.env`; for the local container remove them |
| With Aura, the graph is wiped on every start | Expected with `DEMO_MODE=true`: startup clears the whole graph database and reseeds the sample data. Use a dedicated Aura instance |
| Answers say "Offline demo answer" | Fake model in use: key missing or misnamed. Check `/health/ready` and the logs for `falling back to 'fake'` |
| Qdrant errors about vector size after switching providers | `docker compose down -v`, then `docker compose up -d` (4.3) |
| Neo4j authentication fails after changing `NEO4J_PASSWORD` | `docker compose down -v` (Neo4j sets its password only on first start) |
| `uv sync --frozen` fails in the Docker build | Lockfile out of date: run `uv lock` (or `make lock`) |
| `terraform init`: module not found | Fix 1 in 5.1 |
| Cloud Run rejects the backend (reserved env `PORT`) | Fix 2 in 5.1 |
| Research never finishes on Cloud Run | Fix 3 in 5.1, then issue 6.1 |
| A new API key has no effect on GCP | Secrets ignore later changes. Use 5.8 |
| `build_and_push.sh`: could not resolve the registry | Run step 1 of 5.5 first |
| Frontend on GCP calls the wrong backend URL | It is built in at build time. Rebuild with the correct `NEXT_PUBLIC_API_URL` (5.5 step 2) |
| `gcloud: command not found` | Install the Google Cloud SDK and reopen the terminal |
