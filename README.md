# PayPulse AI

**Intelligent Payment Reliability & Incident Response Platform**
*Detect Early. Diagnose Faster. Keep Payments Running.*
Built by **Team SRE Guardians**

---

## Overview

PayPulse AI is a modular, microservices-based AI SRE platform for financial infrastructure. It simulates deterministic synthetic payment traffic, ingests normalized application and infrastructure telemetry, detects statistical and ML anomalies (`Scikit-learn IsolationForest` + Z-score), correlates cross-service signals to produce evidence-grounded Root Cause Analysis (RCA), and orchestrates human-approved simulated remediation and post-incident reporting.

> **Safety Notice:** PayPulse AI operates exclusively on synthetic payment data. It does not integrate with real UPI/card rails and never collects real credentials, PINs, or OTPs.

---

## Architecture

- **Frontend:** Next.js 15, React 19, TypeScript, Tailwind CSS, Recharts, Lucide Icons (`frontend/`)
- **API Gateway:** Nginx reverse proxy with rate limiting, body limits, timeouts, and `X-Correlation-ID` propagation (`infrastructure/nginx/`)
- **Backend Microservices:**
  - `services/payment-service` (`:8001`) — Deterministic synthetic payment engine & 5 demo scenarios (`payments` schema)
  - `services/telemetry-service` (`:8002`) — Event/metric ingestion, PII redaction, normalization, aggregation, OTel (`telemetry` schema)
  - `services/ai-engine` (`:8003`) — Scikit-learn anomaly detection, event correlation, evidence-grounded RCA (configurable LLM + local deterministic fallback), SRE runbooks (`ai_engine` schema)
  - `services/incident-service` (`:8004`) — Idempotent incident deduplication, lifecycle state machine, mandatory human approval gate, simulated recovery verification, Markdown/JSON reports (`incidents` schema)
- **Data & Messaging:** PostgreSQL 16 (least-privilege schema-per-service isolation) and Redis Streams (broker-independent event contracts in `shared/events/`)
- **Observability & DevOps:** Prometheus, Grafana, Loki, OpenTelemetry, Docker Compose, Kubernetes (Kustomize + HPA + NetworkPolicies + Ingress), GitHub Actions (GHCR + Trivy + rollback), Terraform

---

## Documentation

- [Local Setup &amp; Run Guide](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/local-setup.md)
- [System Architecture &amp; Service Boundaries](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/architecture.md)
- [API Contracts &amp; Endpoint Reference](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/api-documentation.md)
- [Security Architecture &amp; Controls](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/security.md)
- [Local &amp; Cloud Deployment Guide](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/deployment.md)
- [Hackathon Demonstration Guide](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/demo-guide.md)
- [Known Limitations](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/known-limitations.md)
- [SLO & Error Budget Burn-Rate Engine](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/slo-and-error-budget.md)
- [Change-Correlation & Canary Rollback](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/deployment-correlation.md)
- [Database Pool & Slow-Query Inspector](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/db-inspector.md)
- [PayPulse MCP Server](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/mcp-server.md)

---

## Quick Start (Local Docker Compose)

```bash
cp .env.example .env
docker compose up --build -d --wait
docker compose ps
python3 scripts/verify_e2e.py
```

Open `http://localhost:3000/dashboard` to explore the UI, or see [docs/deployment.md](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/deployment.md) for custom port overrides, Kubernetes, and Terraform setup.
