# 13 – Terraform: Reusable Modules, Three Clouds, Three Environments

## What are we building?

Three Terraform roots for this project – `deployment/aws`, `deployment/azure`, `deployment/gcp` – each
composing shared modules from `shared-infrastructure/terraform/<cloud>/modules/`, with per-environment
variable files for dev, staging and prod.

## Why?

The same application (two stateless containers plus a cache, a vector store and a graph store) has to run
in whichever cloud the employer uses. Writing it three times teaches nothing; writing one architecture and
three *implementations* of it teaches everything.

## Which concept does it teach?

Every core Terraform concept in one place: `provider`, `resource`, `variable`, `output`, `local`,
`data`, `module`, remote state, and environment separation via var-files.

---

## 1. Module map (7 modules per cloud, 21 in total)

| Module | AWS | Azure | GCP |
|---|---|---|---|
| `networking` | VPC, 2 AZs, public + private subnets, optional NAT | VNet, delegated subnet | VPC, subnet, optional serverless connector |
| `container-registry` | ECR + lifecycle policy | ACR | Artifact Registry + cleanup |
| `secrets` | Secrets Manager | Key Vault + managed identity | Secret Manager |
| `compute` | ECS Fargate cluster, task definitions, services | Container Apps environment + apps | Cloud Run v2 services |
| `load-balancer` | ALB + path routing + optional ACM/Route 53 | optional Application Gateway | optional global HTTPS LB + serverless NEGs |
| `monitoring` | CloudWatch alarms + dashboard + SNS | Log Analytics + App Insights + alerts | Cloud Monitoring + uptime checks |
| `redis` | ElastiCache (optional) | Azure Cache (optional) | Memorystore (optional) |

Each module has `main.tf`, `variables.tf`, `outputs.tf`, `versions.tf` with pinned providers
(`aws ~> 5.0`, `azurerm ~> 4.0`, `google ~> 6.0`, `terraform >= 1.6`).

## 2. The root is only composition

`deployment/aws/main.tf` reads top to bottom as: network → registry → secrets → load balancer → compute →
monitoring → redis. The interesting Terraform is in the `locals`:

```hcl
locals {
  name = "${var.project_name}-${var.environment}"

  backend_image = var.backend_image != "" ? var.backend_image : "${module.registry.repository_urls["backend"]}:${var.image_tag}"

  # Service discovery namespace is "<name>.local" (see compute module).
  qdrant_url = var.deploy_qdrant_container ? "http://qdrant.${local.name}.local:6333" : var.qdrant_url

  # Without NAT, tasks must run in public subnets with public IPs to pull images.
  task_subnet_ids = var.enable_nat_gateway ? module.networking.private_subnet_ids : module.networking.public_subnet_ids

  backend_env = merge({ ... GRAPH_STORE = var.graph_store, NEO4J_URI = var.neo4j_uri ... }, var.extra_backend_env)
}
```

Those three locals are the whole cost/complexity dial: a NAT gateway or not, a Qdrant container or Qdrant
Cloud, an in-cluster service name or an external URL.

Project 2 adds variables the other projects do not have: `graph_store`, `neo4j_uri`, `neo4j_user` and the
sensitive `neo4j_password`, because the graph database is an external managed dependency (Neo4j Aura).

## 3. Environments

```text
deployment/aws/
├── main.tf  variables.tf  outputs.tf  versions.tf
└── environments/
    ├── dev/      terraform.tfvars.example   backend.hcl.example
    ├── staging/  terraform.tfvars.example   backend.hcl.example
    └── prod/     terraform.tfvars.example   backend.hcl.example
```

One root, several var-files – not one directory per environment, and not workspaces. Dev is deliberately
cheap:

```hcl
enable_nat_gateway      = false     # a NAT gateway is billed per hour AND per GB
use_fargate_spot        = true
deploy_qdrant_container = true      # instead of paying for Qdrant Cloud
desired_count           = 1
enable_redis            = false     # in-process fakeredis is fine for a demo
graph_store             = "memory"  # no Neo4j Aura instance needed for a first deploy
```

Prod turns those on: NAT, two replicas, managed Redis, alerts, and a real `neo4j_uri`.

## 4. Remote state

Never hard-coded. Each environment has a `backend.hcl.example`:

```hcl
bucket         = "YOUR-ORG-terraform-state"
key            = "project-02-enterprise-intelligence/aws/dev/terraform.tfstate"
region         = "us-east-1"
dynamodb_table = "terraform-state-locks"
encrypt        = true
```

```bash
terraform init -backend-config=environments/dev/backend.hcl
```

Azure uses an Azure Storage container, GCP uses a GCS bucket; create them once with
`shared-infrastructure/terraform/scripts/bootstrap-state-{aws,azure,gcp}.sh`. Details in
`docs/REMOTE_STATE.md` at the repository root.

## 5. Secrets

Sensitive values are **never** written into `terraform.tfvars`. The example file says so and lists them
commented out:

```hcl
# jwt_secret = "..."                  # JWT_SECRET
# llm_api_key = "..."                 # LLM_API_KEY
# supabase_service_role_key = "..."   # SUPABASE_SERVICE_ROLE_KEY
# neo4j_password = "..."              # NEO4J_PASSWORD
```

CI passes them as `TF_VAR_<name>` environment variables (`.github/actions/terraform-vars`), Terraform
writes them into Secrets Manager / Key Vault / Secret Manager, and the container reads them as secret
references – never as plain environment values in the task definition.

## Files to open

- `deployment/aws/main.tf`, `variables.tf`, `outputs.tf`, `versions.tf`
- `deployment/aws/environments/dev/terraform.tfvars.example` and `backend.hcl.example`
- `shared-infrastructure/terraform/aws/modules/compute/main.tf` – the ECS task definitions
- `shared-infrastructure/terraform/README.md` – the concept walkthrough
- `deployment/azure/main.tf`, `deployment/gcp/main.tf` – the same architecture, twice more

## Command to run

No cloud credentials are needed to validate:

```bash
make terraform-validate         # fmt -check + init -backend=false + validate for all three roots
```

or one root at a time:

```bash
terraform -chdir=deployment/aws init -backend=false
terraform -chdir=deployment/aws validate
terraform -chdir=deployment/aws fmt -check -recursive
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

`terraform validate` checks syntax, types and module wiring **without touching a cloud account**. It is
the fastest feedback loop in infrastructure work and it belongs in CI (`terraform-validate.yml`).

## Modification students can try

Set `deploy_qdrant_container = false` and `qdrant_url = "https://xyz.cloud.qdrant.io:6333"` in a copy of
the dev tfvars, run `terraform validate` again, and read the diff in `local.qdrant_url`. Then add a
`neo4j_database` variable and thread it through to `backend_env` – three files, no module changes.

## Common errors

- `terraform init` without `-backend=false` while you have no state bucket yet – it will try to create/lock remote state.
- Committing `terraform.tfvars` (it is git-ignored for a reason) or `.terraform.lock.hcl` churn.
- Changing `project_name` after an apply: most resources are named from it, so Terraform plans a full replacement.
- Expecting `validate` to catch cloud-side errors (quota, IAM, name collisions). Only `plan` and `apply` see those.

## Production extension

Split state per layer (network vs application), add `terraform plan` output as a PR comment, enforce policy
with OPA/Sentinel or `checkov` (already in `security.yml`), and use separate cloud accounts/subscriptions
/projects per environment rather than only separate state keys.
