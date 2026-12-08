# PayPulse AI

**Intelligent Payment Reliability & Incident Response Platform**  
*Detect Early. Diagnose Faster. Keep Payments Running.*  
Built by **Team SRE Guardians**

---

## Overview

PayPulse AI is a modular, microservices-based AI SRE platform for financial infrastructure. It simulates synthetic payment traffic, ingests normalized application and infrastructure telemetry, detects statistical and ML anomalies, correlates cross-service signals to produce evidence-grounded Root Cause Analysis (RCA), and orchestrates human-approved simulated remediation and post-incident reporting.

> **Safety Notice:** PayPulse AI operates exclusively on synthetic payment data. It does not integrate with real UPI/card rails and never collects real credentials, PINs, or OTPs.

---

## Architecture

- **Frontend:** Next.js, React, TypeScript, Tailwind CSS, Recharts, Lucide Icons (`frontend/`)
- **API Gateway:** Nginx reverse proxy with rate limiting and correlation ID propagation (`infrastructure/nginx/`)
- **Microservices:**
  - `services/payment-service` — Synthetic payment transaction engine & 5 deterministic demo scenarios
  - `services/telemetry-service` — Event/metric ingestion, normalization, and time-series aggregation
  - `services/ai-engine` — Scikit-learn anomaly detection, event correlation, evidence-grounded RCA (configurable LLM + deterministic local fallback), runbook recommendations
  - `services/incident-service` — Deduplicated incident lifecycle, human-in-the-loop approvals, simulated remediation, and report generation
- **Data & Messaging:** PostgreSQL (schema-per-service isolation) and Redis Streams (broker-independent event contracts)
- **Observability & DevOps:** Prometheus, Grafana, Loki, OpenTelemetry, Docker Compose, Kubernetes, GitHub Actions (GHCR), Terraform

See [docs/architecture.md](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/architecture.md) and [docs/api-documentation.md](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/docs/api-documentation.md) for full specifications.

---

## Implementation Progress

- [x] **Phase 1:** Repository setup, architecture design, API contracts, event schemas, and service boundaries
- [x] **Phase 2:** Payment Simulation Service (`services/payment-service`)
- [x] **Phase 3:** Telemetry Service & Event Processing (`services/telemetry-service`)
- [x] **Phase 4:** AI Engine (`services/ai-engine`)
- [x] **Phase 5:** Incident Management Service (`services/incident-service`)
- [x] **Phase 6:** Frontend SaaS Dashboard (`frontend/`)
- [x] **Phase 7:** Docker Compose & Local Integration Testing (`docker-compose.yml`, Nginx Gateway, PostgreSQL migrations)
- [x] **Phase 8:** Observability (Prometheus, Grafana, Loki, OpenTelemetry), Security Hardening & GitHub Actions CI/CD
- [x] **Phase 9:** Kubernetes Manifests (`infrastructure/kubernetes/`) & Modular Terraform (`infrastructure/terraform/`)
- [ ] **Phase 10:** Final Documentation & End-to-End Hackathon Demo
