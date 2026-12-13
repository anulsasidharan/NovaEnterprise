# Kubernetes (optional, advanced extension) - NovaEnterprise Intelligence Platform (Project 2)

The minimum student path is Docker Compose locally and ECS Fargate / Container Apps /
Cloud Run in the cloud. This folder shows the *same two containers* as Kubernetes
manifests so the concepts map onto EKS, AKS and GKE.

```text
Ingress (nginx)  ->  Service novaintel-frontend  ->  Deployment novaintel-frontend (HPA)
   /api,/health  ->  Service novaintel-backend   ->  Deployment novaintel-backend  (HPA)
ConfigMap novaintel-backend-config   Secret novaintel-backend-secrets
```

## Try it locally (kind / minikube / Docker Desktop)

```bash
# 1. build images and load them into the local cluster (kind example)
docker build -t novaintel-backend:dev -f backend/Dockerfile .
docker build -t novaintel-frontend:dev ./frontend
kind load docker-image novaintel-backend:dev novaintel-frontend:dev

# 2. secrets (never commit secret.yaml)
cp deployment/kubernetes/secret.template.yaml deployment/kubernetes/secret.yaml
kubectl apply -f deployment/kubernetes/secret.yaml

# 3. everything else, pointing the images at the local tags
cd deployment/kubernetes
kustomize edit set image REGISTRY/novaintel/backend=novaintel-backend:dev REGISTRY/novaintel/frontend=novaintel-frontend:dev
kubectl apply -k .
kubectl -n novaintel get pods -w
```

Add `127.0.0.1 novaintel.local` to your hosts file and open http://novaintel.local (with ingress-nginx installed).

## Managed clusters

| Cloud | Service | Get credentials |
|---|---|---|
| AWS | EKS | `aws eks update-kubeconfig --region us-east-1 --name novaintel-eks` |
| Azure | AKS | `az aks get-credentials --resource-group novaintel-rg --name novaintel-aks` |
| GCP | GKE | `gcloud container clusters get-credentials novaintel-gke --region us-central1 --project PROJECT_ID` |

Then `kubectl apply -k deployment/kubernetes` with the `images:` in `kustomization.yaml`
pointing at ECR / ACR / Artifact Registry. Image pull auth: EKS uses the node IAM role,
AKS uses `az aks update --attach-acr`, GKE uses the node service account.

## Rollback

```bash
kubectl -n novaintel rollout history deployment/novaintel-backend
kubectl -n novaintel rollout undo deployment/novaintel-backend            # previous revision
kubectl -n novaintel rollout undo deployment/novaintel-backend --to-revision=2
```

See `../../../docs/KUBERNETES.md` for the full mapping and production notes.
