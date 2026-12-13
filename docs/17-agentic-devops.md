# 17 – Agentic DevOps: Deploying This Project with an Agent

## What are we building?

Using the controlled deployment agent in `deployment-agent/` to deploy **this** project: it inspects CI,
Terraform plans and health with read-only tools, classifies risk, asks a human when it matters, and only
then triggers an allowlisted deployment script.

## Why?

This is the last idea of the course and the most easily done badly. An agent with cloud credentials and a
shell is a breach waiting to happen. An agent with **read-only inspection, an allowlist and an approval
gate** is a genuinely useful teammate.

## Which concept does it teach?

The controlled-autonomy model: the agent's job is to *analyse and recommend*; execution is narrow,
audited, and gated by a human for anything that can hurt.

---

## 1. The control model

```text
User request
   ↓
Deployment agent analysis        (LLM + deterministic risk rules)
   ↓
Read-only inspection             get_ci_status, get_test_results, get_terraform_plan,
                                 run_terraform_validate, read_deployment_logs, get_service_health
   ↓
Recommendation                   risk level + reasons + what it wants to do
   ↓
Human approval                   interrupt() for prod/staging, or HIGH risk anywhere
   ↓
Allowlisted deployment tool      deployment/scripts/deploy.sh <cloud> <env> <tag>   (fixed argv)
   ↓
Validation                       health checks + smoke tests
   ↓
Audit                            who / what / where / plan / approver / result / timestamps
```

The agent never writes shell. `deploy_agent/tools/executors.py` builds fixed argument vectors and
validates every argument against an enum; there is no `shell=True` anywhere.

## 2. The deployment graph

```text
understand_request → environment_check → ci_status → terraform_validate → terraform_plan_analysis
→ risk_classification ──HIGH──→ human_review ──→ deployment_approval
                     └─LOW/MED─────────────────↗
→ deploy → health_checks → smoke_tests ──FAIL──→ diagnose → recommend_fix → human approval → safe_retry (max 1)
                                        └─PASS──→ generate_report → END
```

Risk is not left to the model. Deterministic rules apply on top: destroying or replacing a stateful
resource (database, cache, storage) is HIGH; production is at least MEDIUM; a failed CI run blocks before
Terraform ever runs.

## 3. What this means for Project 2 specifically

This project has the most stateful dependencies of the three, so the risk rules bite hardest here:

| Change | Risk | Why |
|---|---|---|
| bump the container image tag | LOW in dev | stateless replace |
| turn on `enable_redis` | MEDIUM | creates a managed cache |
| change `graph_store` from `memory` to `neo4j` | MEDIUM | new external dependency; `/health/ready` can go `degraded` |
| anything that replaces the Qdrant container/volume | HIGH | the vector index is state; re-ingestion is required |
| destroy in prod | HIGH → human review | irreversible |

After a deploy the agent runs the same smoke test students run by hand, which for this project includes
one **real research question** – so "the deployment is healthy" means the graph, the vector store, the
database and the LLM provider all actually work together, not just that a port is open.

## 4. Running it

```bash
cd deployment-agent
make setup
PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m deploy_agent.cli \
  deploy --project project-02-enterprise-intelligence --cloud gcp --env dev --role developer
```

Mock mode needs no credentials and no cloud. Scenarios live in `deployment-agent/scenarios/`:
`healthy.json`, `smoke_failure.json`, `destructive_plan.json`, `ci_failed.json`.

## Files to open

- `deployment-agent/deploy_agent/graph.py` – the deployment graph
- `deployment-agent/deploy_agent/state.py` – `DeploymentState`
- `deployment-agent/deploy_agent/tools/policy.py` – RBAC × environment matrix
- `deployment-agent/deploy_agent/tools/executors.py` – fixed argv, never a shell
- `deployment-agent/deploy_agent/audit.py`
- `deployment-agent/docs/SECURITY.md`, `deployment-agent/docs/RUNBOOK.md`

## Command to run

```bash
# happy path for this project
PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m deploy_agent.cli \
  deploy --project project-02-enterprise-intelligence --cloud gcp --env dev --role developer

# what happens when a developer aims at production
PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m deploy_agent.cli \
  deploy --project project-02-enterprise-intelligence --cloud aws --env prod --role developer

# a plan that destroys a stateful resource
DEPLOY_AGENT_SCENARIO=destructive_plan .venv/Scripts/python.exe -m deploy_agent.cli \
  deploy --project project-02-enterprise-intelligence --cloud aws --env staging --role release_manager
```

## What students should observe

```text
Deployment agent [mock mode, scenario=healthy]
request: project-02-enterprise-intelligence → gcp/dev as developer (demo-user)

  ✓ understand_request       completed    209 ms
  ✓ environment_check        completed    249 ms
  ✓ ci_status                completed    331 ms
  ✓ terraform_validate       completed    231 ms
  ✓ terraform_plan_analysis  completed    319 ms
  ✓ risk_classification      completed    220 ms
  ✓ deployment_approval      completed    132 ms
  ✓ deploy                   completed    353 ms
  ✓ health_checks            completed    330 ms
  ✓ smoke_tests              completed    242 ms
  ✓ generate_report          completed    320 ms

result: succeeded
summary: Deployment of project-02-enterprise-intelligence -> gcp/dev succeeded; health and smoke tests passed.
deployment_id: dep_c7f3b7c14202  (audit: ./data/audit.jsonl)
```

Eleven nodes, and `deployment_approval` completed **without** pausing – because dev + LOW risk is
auto-approved by policy. Point at that line and then run the prod variant: the same graph stops at
`environment_check` with `role 'developer' may not deploy to 'prod'`. The policy, not the model, made both
decisions.

Open `deployment-agent/data/audit.jsonl` afterwards: one append-only record per deployment with who asked,
what was deployed, which plan, who approved, and the result.

## Modification students can try

Add a Project-2-specific rule to the risk classifier: any plan that changes `graph_store` or replaces the
Qdrant service is at least MEDIUM and requires an approval note explaining the re-ingestion plan. Then run
the destructive scenario and watch the extra gate appear.

## Common errors

- Giving the agent broad cloud credentials "just for the demo". The whole lesson is the narrow allowlist.
- Letting the LLM generate the command instead of the *arguments to a fixed command*.
- Auto-retrying more than once; `safe_retry` is capped at one attempt on purpose.
- `UnicodeEncodeError` on a legacy Windows console – set `PYTHONIOENCODING=utf-8`.

## Production extension

Wire the agent into `deploy-production.yml` as a pre-apply gate that posts its risk assessment to the PR,
give it read-only cloud roles per environment, send approvals to Slack with the plan summary attached, and
feed `workflow_events`-style deployment history back into its context so it can recognise a recurring
failure mode.
