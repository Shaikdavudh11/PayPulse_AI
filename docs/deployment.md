# PayPulse AI — Local & Cloud Deployment Guide

## 1. Local Development with Docker Compose

### Prerequisites
- Docker Engine `>= 24.0` and Docker Compose `v2`
- At least `4 GB` RAM allocated to Docker Desktop

### Setup & Boot
1. Copy the environment template:
   ```bash
   cp .env.example .env
   ```
2. (Optional) Configure an LLM provider in `.env` (`LLM_PROVIDER=gemini` or `openai_compatible` + `LLM_API_KEY`). Leave `LLM_PROVIDER=none` to use the built-in Scikit-learn + deterministic RCA fallback.
3. Build and start the complete 11-container platform:
   ```bash
   docker compose up --build -d --wait
   ```
   > **Port Override Note:** If local ports such as `8080` or `9090` are already occupied on your host, override them inline:
   > `GATEWAY_PORT=18080 FRONTEND_PORT=13000 PROMETHEUS_PORT=19090 GRAFANA_PORT=13001 LOKI_PORT=13100 docker compose up --build -d --wait`

### Useful Compose Commands
- **Check service health:** `docker compose ps`
- **Stream logs:** `docker compose logs -f` (or `docker compose logs -f ai-engine`)
- **Run automated E2E check:** `python3 scripts/verify_e2e.py`
- **Stop & clean volumes:** `docker compose down -v`

### Local Endpoints
| Component | Default URL |
| :--- | :--- |
| Frontend Dashboard | `http://localhost:3000/dashboard` |
| Nginx API Gateway | `http://localhost:8080/health` |
| Prometheus | `http://localhost:9090` |
| Grafana (`admin` / `.env`) | `http://localhost:3001` |
| Loki Ready Check | `http://localhost:3100/ready` |

---

## 2. Kubernetes Deployment

Manifests are organized via Kustomize under `infrastructure/kubernetes/`:
- `base/`: Namespace, ConfigMaps, Secret template, Postgres StatefulSet + PVC, Redis + PVC, Deployments, Services, HPAs, Ingress, and NetworkPolicies.
- `overlays/dev/`: Lightweight 1-replica overlay.
- `overlays/prod/`: Production Ingress host and warning-level logging.

### Steps
1. Create a real Kubernetes Secret from `infrastructure/kubernetes/base/secret.example.yaml` (never commit real secrets):
   ```bash
   kubectl create namespace paypulse --dry-run=client -o yaml | kubectl apply -f -
   # Populate paypulse-secrets via External Secrets Operator or sealed secrets
   ```
2. Preview rendered manifests:
   ```bash
   kubectl kustomize infrastructure/kubernetes/overlays/prod
   ```
3. Apply to the cluster:
   ```bash
   kubectl apply -k infrastructure/kubernetes/overlays/prod
   kubectl -n paypulse rollout status deployment/payment-service
   kubectl -n paypulse rollout status deployment/telemetry-service
   kubectl -n paypulse rollout status deployment/ai-engine
   kubectl -n paypulse rollout status deployment/incident-service
   kubectl -n paypulse rollout status deployment/nginx-gateway
   kubectl -n paypulse rollout status deployment/frontend
   ```

---

## 3. Cloud Infrastructure with Terraform

Modular Terraform IaC lives in `infrastructure/terraform/modules/`:
- `networking` (VPC, public/private subnets, DB security group)
- `container_registry` (immutable-tag registry + lifecycle retention)
- `database` (private encrypted PostgreSQL)
- `container_hosting` (managed Kubernetes cluster & node group)
- `monitoring` (log group & SRE alert topic)

### Example Usage (`aws-example`)
> **Cost Guardrail:** Only run `terraform apply` after reviewing `terraform plan` and approving cloud resource costs.

```bash
cd infrastructure/terraform/environments/aws-example
cp terraform.tfvars.example terraform.tfvars
export TF_VAR_db_master_password="<strong-password>"
terraform init
terraform plan
```

---

## 4. CI/CD & Rollback (GitHub Actions + GHCR)

Each service has an independent path-filtered workflow in `.github/workflows/` (`frontend-ci.yml`, `payment-ci.yml`, `telemetry-ci.yml`, `ai-engine-ci.yml`, `incident-ci.yml`).
- Images are pushed to GHCR tagged with immutable Git commit SHAs (`ghcr.io/<owner>/paypulse-<service>:<sha>`).
- Failed health rollouts automatically trigger `kubectl rollout undo`.
- Manual targeted deployment or rollback to any prior SHA is available via `.github/workflows/deploy.yml`.
