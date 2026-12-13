# 14 – CI/CD with GitHub Actions

## What are we building?

Eight workflows at the repository root that cover all three projects: four that run on every pull request
and three that deploy, plus one reusable deployment workflow they share.

## Why?

Tests that only run on a laptop are optional. A pipeline makes them mandatory, and it is where the safety
rules of this course become enforceable: production needs a human approval, and nothing deploys that has
not passed tests, security scanning and `terraform validate`.

## Which concept does it teach?

The CI/CD split. **CI** proves a change is safe: lint, test, scan, build, validate. **CD** ships it:
build and push images, plan, gate, apply, verify. Also GitHub Environments as approval gates and OIDC
instead of long-lived cloud keys.

---

## 1. The workflows

| File | Trigger | Does |
|---|---|---|
| `test.yml` | PR + push to main/develop | matrix over the three projects: ruff + pytest, then npm ci + lint + test + build |
| `security.yml` | PR + schedule | gitleaks, pip-audit, npm audit, Trivy filesystem scan, checkov on Terraform |
| `docker-build.yml` | PR + push | buildx build of both images per project (no push on PR) |
| `terraform-validate.yml` | PR touching infrastructure | `fmt -check` + `init -backend=false` + `validate` for all 9 roots |
| `deploy-dev.yml` | manual, or push to `develop` | build → push → plan → apply → smoke, **no** approval |
| `deploy-staging.yml` | manual | same, GitHub Environment `staging` |
| `deploy-production.yml` | manual | same, Environment `production` with required reviewers, plus a rollback job |
| `_deploy.yml` | called by the three above | the shared implementation |

Composite actions in `.github/actions/` avoid copy-paste: `setup-python-project`, `setup-node-project`,
`cloud-login` (OIDC for all three clouds), `terraform-vars` (secrets → `TF_VAR_*`).

## 2. The CI pipeline

```text
pull request
   ├── test.yml               ruff check → pytest (73 tests, offline)
   │                          npm ci → lint → vitest (14 tests) → next build
   ├── security.yml           gitleaks → pip-audit → npm audit → trivy → checkov
   ├── docker-build.yml       docker buildx (backend + frontend), no push
   └── terraform-validate.yml fmt -check → init -backend=false → validate × 9 roots
```

The matrix runs the three projects in parallel with identical steps – which is only possible because every
project has the same layout (`requirements.txt`, `pyproject.toml`, `frontend/package.json`). The workflow
header says so explicitly.

Tests run with `DEMO_MODE: "true"` and the fake providers, so CI needs **no secrets at all**. That is
worth stating to students: a test suite that requires an API key is a test suite that will be skipped.

## 3. The CD pipeline

```text
workflow_dispatch (project, cloud, image_tag)
   ↓
cloud-login (OIDC)          aws-actions/configure-aws-credentials | azure/login | google-github-actions/auth
   ↓
bootstrap registry          terraform apply -target=module.registry   (first run only)
   ↓
build & push                deployment/scripts/build_and_push.sh <cloud> <env> <tag>
   ↓
terraform plan              uploaded as an artifact
   ↓
GitHub Environment gate     dev: none · staging: reviewers · production: required reviewers
   ↓
terraform apply
   ↓
smoke test                  deployment/scripts/smoke_test.sh <cloud> <env>
   ↓
monitoring validation
```

Production also carries a manual `rollback` job (`workflow_dispatch`) that shifts traffic back to the
previous revision – see `docs/ROLLBACK.md` at the repository root.

## 4. Secrets and OIDC

No cloud access keys are stored. Each cloud is authenticated with a federated identity:

| Cloud | Action | Repository secret / variable |
|---|---|---|
| AWS | `aws-actions/configure-aws-credentials` | `AWS_ROLE_TO_ASSUME`, `AWS_REGION` |
| Azure | `azure/login` (federated) | `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` |
| GCP | `google-github-actions/auth` (WIF) | `GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_SERVICE_ACCOUNT` |

Application secrets (`TF_VAR_llm_api_key`, `TF_VAR_jwt_secret`, `TF_VAR_neo4j_password`,
`TF_VAR_supabase_service_role_key`, …) come from GitHub Secrets and are turned into `TF_VAR_*` by the
`terraform-vars` composite action, which skips empty ones. The full list is in `docs/CICD.md` at the
repository root.

## Files to open

- `.github/workflows/test.yml` – the matrix and the offline environment
- `.github/workflows/_deploy.yml` – the reusable deploy job
- `.github/workflows/deploy-production.yml` – the approval gate and rollback job
- `.github/actions/cloud-login/action.yml`, `.github/actions/terraform-vars/action.yml`
- `docs/CICD.md` (repository root) – required secrets and variables

## Command to run

Locally, run what CI runs:

```bash
make lint                                        # ruff + npm run lint
make test                                        # pytest
cd frontend && npm run test && npm run build
make terraform-validate
docker build -f backend/Dockerfile -t nova-backend:ci .
```

Validate the workflow YAML the way CI does:

```bash
docker run --rm -v "$PWD/../.github:/repo/.github" -w /repo rhysd/actionlint:latest -color
```

## What students should observe

Every one of those commands passes locally before it ever runs on GitHub. That is the point of keeping CI
steps identical to the `make` targets: the pipeline holds no secret knowledge.

`test.yml` for this project runs `73 passed` on the backend and `14 passed` plus a successful
`next build` (18 routes) on the frontend.

## Modification students can try

Add a job to `test.yml` that runs `.venv/bin/python -m tests.evaluation.evaluate` and fails the build if
any metric drops below its threshold. You now have quality regression detection in CI – the AI equivalent
of a failing unit test.

## Common errors

- Expecting `deploy-dev.yml` to work before the state bucket exists; run the bootstrap script once per cloud.
- Forgetting to create the GitHub Environments (`dev`, `staging`, `production`, and the `<env>-apply` gates); the workflow will not pause where you expect.
- Adding a secret to the repository but not to `terraform-vars`, so Terraform never sees it.
- `paths:` filters excluding your change, so nothing runs and the PR looks green.

## Production extension

Add a `plan` comment bot on PRs that touch `deployment/`, require the security workflow to pass as a branch
protection rule, sign images with cosign and verify the signature at deploy time, and record deployments
(commit, image digest, approver) in a change log the deployment agent can read.
