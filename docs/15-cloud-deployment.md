# 15 – Cloud Deployment: AWS, Azure, GCP

## What are we building?

The exact commands to take this project from a laptop to any of the three clouds, plus an honest status
matrix of what has actually been verified.

## Why?

"It works on my machine" is where most course projects stop. The gap between a working Compose stack and a
running cloud service is where students meet registries, secrets, load balancers, health checks and
managed dependencies.

## Which concept does it teach?

One architecture, three implementations. Also: which parts of this system you should *not* run yourself
(the graph and vector databases) once you are paying for uptime.

---

## 1. Status – what is real

| Status | Meaning | Applies to |
|---|---|---|
| **implemented** | the code/config exists in the repository | all Terraform roots, modules, scripts, workflows, Kubernetes manifests |
| **validated locally** | proven on this machine | `pytest` 73 passed · `next build` 18 routes · `docker compose up` 5 healthy containers · canonical question end-to-end against real Qdrant + Neo4j · `terraform fmt/validate` for all 3 roots · `actionlint` clean |
| **requires cloud credentials** | correct as far as it can be checked without an account | `terraform plan`/`apply`, OIDC federation, registry pushes, ALB / Container Apps / Cloud Run behaviour, Neo4j Aura and Qdrant Cloud connectivity |
| **actually deployed** | running in a cloud right now | **nothing** – no cloud credentials were available |

Do not tell a student this has been deployed. It has been *validated* up to the point where an account is
required.

## 2. Architecture mapping

| Purpose | AWS | Azure | GCP |
|---|---|---|---|
| Container registry | ECR | ACR | Artifact Registry |
| Compute | ECS Fargate | Container Apps | Cloud Run |
| Ingress | ALB (path routing) | Container Apps ingress (+ optional App Gateway) | run.app URLs (+ optional HTTPS LB) |
| Secrets | Secrets Manager | Key Vault | Secret Manager |
| Cache | ElastiCache (optional) | Azure Cache (optional) | Memorystore (optional) |
| Logs / metrics | CloudWatch | Log Analytics + App Insights | Cloud Logging + Monitoring |
| Network | VPC | VNet | VPC |

Two dependencies stay **managed and external in every cloud**:

- **Supabase** – Postgres, Auth, Storage, RLS.
- **Qdrant Cloud** – or, for a cheap dev deploy, `deploy_qdrant_container = true`.
- **Neo4j Aura** – the graph database. There is no in-cluster option in these roots; for a first deploy
  set `graph_store = "memory"` and the platform runs with the in-memory graph (rebuilt at start-up from
  the seeded records). Switch to `neo4j` plus an Aura URI when you want persistence and the Cypher console.

That is the Project 2 difference: it has one more stateful dependency than Projects 1 and 3.

## 3. Deploy to AWS

```bash
cd project-02-enterprise-intelligence

# 0. once per cloud: create the remote-state bucket + lock table
../shared-infrastructure/terraform/scripts/bootstrap-state-aws.sh

# 1. configuration
cp deployment/aws/environments/dev/terraform.tfvars.example deployment/aws/environments/dev/terraform.tfvars
cp deployment/aws/environments/dev/backend.hcl.example      deployment/aws/environments/dev/backend.hcl
export TF_VAR_jwt_secret="$(openssl rand -hex 32)"
export TF_VAR_llm_api_key="sk-..."          # or keep llm_provider = "fake"
export TF_VAR_neo4j_password="..."          # only when graph_store = "neo4j"

# 2. create the registry first, then build and push
terraform -chdir=deployment/aws init -backend-config=environments/dev/backend.hcl
terraform -chdir=deployment/aws apply -target=module.registry -var-file=environments/dev/terraform.tfvars
./deployment/scripts/build_and_push.sh aws dev "$(git rev-parse --short HEAD)"

# 3. deploy
./deployment/scripts/deploy.sh aws dev "$(git rev-parse --short HEAD)"

# 4. verify
./deployment/scripts/smoke_test.sh aws dev

# 5. destroy when the demo is over
./deployment/scripts/destroy.sh aws dev
```

`deploy.sh` refuses `--auto-approve` outside dev:

```bash
if [[ "$AUTO_APPROVE" == true && "$ENVIRONMENT" != "dev" ]]; then
  die "--auto-approve is only allowed for dev. staging/prod require a reviewed plan."
fi
```

## 4. Deploy to Azure

```bash
az login && az account set --subscription "<id>"
../shared-infrastructure/terraform/scripts/bootstrap-state-azure.sh
cp deployment/azure/environments/dev/terraform.tfvars.example deployment/azure/environments/dev/terraform.tfvars
terraform -chdir=deployment/azure init -backend-config=environments/dev/backend.hcl
terraform -chdir=deployment/azure apply -target=module.registry -var-file=environments/dev/terraform.tfvars
./deployment/scripts/build_and_push.sh azure dev "$(git rev-parse --short HEAD)"
./deployment/scripts/deploy.sh       azure dev "$(git rev-parse --short HEAD)"
./deployment/scripts/smoke_test.sh   azure dev
./deployment/scripts/destroy.sh      azure dev
```

## 5. Deploy to GCP

```bash
gcloud auth login && gcloud config set project <project-id>
../shared-infrastructure/terraform/scripts/bootstrap-state-gcp.sh
cp deployment/gcp/environments/dev/terraform.tfvars.example deployment/gcp/environments/dev/terraform.tfvars
terraform -chdir=deployment/gcp init -backend-config=environments/dev/backend.hcl
terraform -chdir=deployment/gcp apply -target=module.registry -var-file=environments/dev/terraform.tfvars
./deployment/scripts/build_and_push.sh gcp dev "$(git rev-parse --short HEAD)"
./deployment/scripts/deploy.sh       gcp dev "$(git rev-parse --short HEAD)"
./deployment/scripts/smoke_test.sh   gcp dev
./deployment/scripts/destroy.sh      gcp dev
```

## 6. Before your first real apply – check the container port

The Terraform roots configure the container port for the backend as `8000` and the frontend as `3000`
(`services.backend.port` / `services.frontend.port` in `deployment/<cloud>/main.tf`). **This project's
images listen on 8001 and 3001**: `backend/Dockerfile` ends with `--port 8001` and `frontend/Dockerfile`
sets `PORT=3001` with `EXPOSE 3001`.

Before deploying, make the two agree – either change `port` (and `health_check_path`'s target) in the
Terraform root to `8001` / `3001`, or change the images to listen on 8000 / 3000. If they disagree, the
containers start and the load-balancer health check never passes, which looks like a mysterious crash
loop. This is a good teaching moment: **the health check is the contract between your image and your
orchestrator.**

## 7. Verification after deployment

`smoke_test.sh` resolves the URL from Terraform outputs (or `BASE_URL`) and checks:

```text
/health          backend up
/health/ready    database, redis, vector_store, graph_store, llm
/api/health      frontend up
demo login       auth configured
one research run completes with citations and multiple strategies
```

The same checks the offline `scripts/smoke_test.py` runs – locally it reports `15/15 checks passed`.

## Files to open

- `deployment/scripts/deploy.sh`, `build_and_push.sh`, `smoke_test.sh`, `rollback.sh`, `destroy.sh`
- `deployment/aws/main.tf`, `deployment/azure/main.tf`, `deployment/gcp/main.tf`
- `docs/CLOUD_MAPPING.md`, `docs/CLOUD_COST_GUIDE.md`, `docs/DEPLOYMENT_RUNBOOK.md` (repository root)
- `deployment/kubernetes/README.md` – the optional EKS/AKS/GKE path

## Command to run

Without credentials, everything up to `plan`:

```bash
make terraform-validate
bash -n deployment/scripts/*.sh          # syntax-check the scripts
```

## What students should observe

```text
== deployment/aws
Success! The configuration is valid.
== deployment/azure
Success! The configuration is valid.
== deployment/gcp
Success! The configuration is valid.
```

Three clouds, one application, one command to check all of it – and a clear line between what has been
proven and what needs an account.

## Modification students can try

Run `terraform plan` against a free-tier account with `graph_store = "memory"`, `enable_redis = false`,
`deploy_qdrant_container = true`, `enable_nat_gateway = false`. Read the plan and count the resources that
cost money per hour. Then flip `enable_nat_gateway = true` and re-plan to see what a single line of
configuration adds.

## Common errors

- Deploying before the registry exists – build and push cannot target a repository Terraform has not created yet; hence the `-target=module.registry` step.
- Container port mismatch (see section 6) – health checks fail and the service never stabilises.
- Setting `graph_store = "neo4j"` without an Aura instance reachable from the VPC/VNet; `/health/ready` reports `degraded`.
- Forgetting `CORS_ORIGINS` – the frontend loads and every API call fails in the browser. The roots set it from the load-balancer URL.
- Leaving a dev environment running. `destroy.sh` exists for a reason; see `docs/CLOUD_COST_GUIDE.md`.

## Production extension

Move Postgres to Supabase or a managed instance in-region, use Qdrant Cloud and Neo4j Aura with private
networking, put a CDN in front of the frontend, add autoscaling policies based on request latency, and run
staging and production in separate accounts/subscriptions/projects rather than only separate state keys.
