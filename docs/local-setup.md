# PayPulse AI — Local Setup & Run Guide

Complete step-by-step instructions to set up and run **PayPulse AI** locally:

1. [Entire Application via Docker Compose](#1-run-the-entire-application-docker-compose) (Recommended)
2. [Backend Microservices Individually](#2-run-backend-microservices-individually)
3. [Frontend Individually](#3-run-the-frontend-individually)
4. [Troubleshooting](#4-troubleshooting)

---

## Prerequisites

- **For Full Stack (Recommended):** Docker `>= 24.0` and Docker Compose `v2` (`4 GB+` RAM allocated to Docker).
- **For Standalone Service Dev (Optional):**
  - Python `3.12` (or `uv` package manager)
  - Node.js `>= 20` and `npm`

---

## Initial Setup (Required Once)

From the repository root:

```bash
cp .env.example .env
```

> **Optional LLM Configuration:** By default `LLM_PROVIDER=none`, so the AI Engine uses Scikit-learn `IsolationForest`, directional Z-scores, and deterministic SRE runbook RCA locally. To enable an LLM provider, set `LLM_PROVIDER=gemini` (or `openai_compatible`) and `LLM_API_KEY=<your-key>` in `.env`.

---

## 1. Run the Entire Application (Docker Compose)

This starts all **11 containers**: PostgreSQL 16, Redis, Payment Service, Telemetry Service, AI Engine, Incident Service, Nginx API Gateway, Next.js Frontend, Prometheus, Loki, and Grafana.

### Option A: Default Ports (`3000`, `8080`, `9090`, `3001`, `3100`)

```bash
docker compose up --build -d --wait
docker compose ps
```

Access URLs:

- **Frontend Dashboard:** `http://localhost:3000/dashboard`
- **Nginx API Gateway:** `http://localhost:8080/health`
- **Grafana (`admin` / `change_me_grafana_local`):** `http://localhost:3001`
- **Prometheus:** `http://localhost:9090`
- **Loki:** `http://localhost:3100/ready`

### Option B: Custom Ports (If `3000`, `8080`, or `9090` Are Already In Use)

```bash
GATEWAY_PORT=18080 \
FRONTEND_PORT=13000 \
PROMETHEUS_PORT=19090 \
GRAFANA_PORT=13001 \
LOKI_PORT=13100 \
NEXT_PUBLIC_API_GATEWAY_URL=http://localhost:18080 \
docker compose up --build -d --wait
```

Access URLs:

- **Frontend Dashboard:** `http://localhost:13000/dashboard`
- **Nginx API Gateway:** `http://localhost:18080/health`
- **Grafana (`admin` / `change_me_grafana_local`):** `http://localhost:13001`
- **Prometheus:** `http://localhost:19090`
- **Loki:** `http://localhost:13100/ready`

### Verify the Full End-to-End Flow

```bash
# Default ports:
python3 scripts/verify_e2e.py

# Or custom ports (Option B):
GATEWAY_URL=http://127.0.0.1:18080 FRONTEND_URL=http://127.0.0.1:13000 python3 scripts/verify_e2e.py
```

### Manage the Stack

```bash
# Check container health
docker compose ps

# Follow logs (all services or a single service)
docker compose logs -f
docker compose logs -f ai-engine

# Stop containers (preserve database volumes)
docker compose down

# Stop containers and delete database/monitoring volumes (clean reset)
docker compose down -v
```

---

## 2. Run Backend Microservices Individually

Each Python microservice runs independently using SQLite by default when PostgreSQL is not configured, and degrades gracefully if Redis is not running.

### A. Payment Service (`:8001`)

```bash
cd services/payment-service
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

# Run lint & tests
.venv/bin/ruff check app tests
.venv/bin/pytest -v

# Start service
PAYMENT_TELEMETRY_ENABLED=false .venv/bin/uvicorn app.main:app --reload --port 8001
```

Health check: `http://localhost:8001/health` · Swagger docs: `http://localhost:8001/docs`

### B. Telemetry Service (`:8002`)

```bash
cd services/telemetry-service
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

# Run lint & tests
.venv/bin/ruff check app tests
.venv/bin/pytest -v

# Start service
ENABLE_STREAM_CONSUMER=false AI_TRIGGER_ENABLED=false .venv/bin/uvicorn app.main:app --reload --port 8002
```

Health check: `http://localhost:8002/health` · Swagger docs: `http://localhost:8002/docs`

### C. AI Engine (`:8003`)

```bash
cd services/ai-engine
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

# Run lint & tests
.venv/bin/ruff check app tests
.venv/bin/pytest -v

# Start service
ENABLE_STREAM_CONSUMER=false INCIDENT_TRIGGER_ENABLED=false .venv/bin/uvicorn app.main:app --reload --port 8003
```

Health check: `http://localhost:8003/health` · Swagger docs: `http://localhost:8003/docs`

### D. Incident Management Service (`:8004`)

```bash
cd services/incident-service
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

# Run lint & tests
.venv/bin/ruff check app tests
.venv/bin/pytest -v

# Start service
ENABLE_STREAM_CONSUMER=false .venv/bin/uvicorn app.main:app --reload --port 8004
```

Health check: `http://localhost:8004/health` · Swagger docs: `http://localhost:8004/docs`

> **Tip:** To connect all 4 local uvicorn processes together without Docker, set `TELEMETRY_SERVICE_URL=http://localhost:8002`, `AI_ENGINE_URL=http://localhost:8003`, `INCIDENT_SERVICE_URL=http://localhost:8004`, `PAYMENT_SERVICE_URL=http://localhost:8001`, and `PAYMENT_TELEMETRY_ENABLED=true`, `AI_TRIGGER_ENABLED=true`, `INCIDENT_TRIGGER_ENABLED=true`.

---

## 3. Run the Frontend Individually

The Next.js frontend connects strictly to the **Nginx API Gateway** (`NEXT_PUBLIC_API_GATEWAY_URL`), so make sure either the full Docker Compose backend or Nginx Gateway is running.

```bash
cd frontend
npm install

# Run typecheck, lint, and production build verification
npm run typecheck
npm run lint
npm run build

# Start local dev server (pointing to Gateway on :8080 or :18080)
NEXT_PUBLIC_API_GATEWAY_URL=http://localhost:8080 npm run dev
```

Open `http://localhost:3000/dashboard`. You can also change the API Gateway URL at runtime on the **Settings** page (`/settings`).

---

## 4. Troubleshooting

- **Port already allocated (`3000`, `8080`, or `9090`):** Another local container or app (such as a Kind cluster or local Grafana) is using that port. Use **Option B** custom ports above.
- **Database password authentication failed:** If you changed `.env` after PostgreSQL already initialized its volume, reset the volume cleanly with:
  ```bash
  docker compose down -v
  ```
  and start again with `docker compose up --build -d --wait`.
- **Docker Hub TLS proxy error when building Python images:** Run `docker compose build` on a network without TLS interception, or ensure `python:3.12-slim` and `alpine:latest` are cached locally.
