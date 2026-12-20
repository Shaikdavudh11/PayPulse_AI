# PayPulse AI — Services Reference (All 12 Services)

---

## 1. Frontend (`frontend/` · `:3000`)
- **What it is:** Next.js 15 + React 19 + TypeScript + Tailwind CSS + Recharts dark-navy SaaS dashboard with 11 views.
- **How it works:** Polls live metrics through the Nginx API Gateway (`services/api.ts`) with `X-Correlation-ID` headers. Contains zero direct DB access and zero AI business logic.
- **Problem it solves:** Eliminates jumping across separate tools during payment outages by unifying payments, SLOs, DB locks, deployments, AI RCA, incidents, MCP tools, and reports in one console.
- **How it is useful:** Gives SREs, developers, and managers instant visibility and safe one-click controls during demos and live operations.

## 2. Nginx API Gateway (`infrastructure/nginx/` · `:8080`)
- **What it is:** Reverse proxy and single public entry point for all API traffic (`/api/payments/*`, `/api/telemetry/*`, `/api/ai/*`, `/api/incidents/*`).
- **How it works:** Enforces rate limiting (`60r/s` + burst), `1m` request body limits, timeouts, security headers, CORS, and propagates `X-Correlation-ID` end-to-end while keeping internal service ports private.
- **Problem it solves:** Prevents direct public exposure of microservices, blocks traffic spikes/abuse, and standardizes tracing across services.
- **How it is useful:** One clean endpoint for the frontend, MCP server, and external clients—easy to attach OIDC/SSO or WAF in production.

## 3. Payment Service (`services/payment-service/` · `:8001`)
- **What it is:** FastAPI microservice owning the `payments` PostgreSQL schema. Simulates deterministic synthetic transactions, release rollouts/rollbacks, and DB pool diagnostics.
- **How it works:** Uses a seeded RNG (`PAYMENT_SIMULATOR_SEED=42`) to run 5 reproducible scenarios (`normal`, `failure_spike`, `high_latency`, `service_outage`, `upstream_failure`). Emits versioned `PayPulseEventEnvelopeV1` events to Redis Streams and Telemetry Service.
- **Problem it solves:** Lets teams safely test failure detection, SLO freezes, DB saturation, and rollbacks without risking real UPI/card rails or PII.
- **How it is useful:** Provides reliable, repeatable fault injection for hackathons, GameDays, and SRE onboarding.

## 4. Telemetry Service (`services/telemetry-service/` · `:8002`)
- **What it is:** FastAPI + OpenTelemetry service owning the `telemetry` schema. Ingests, sanitizes, normalizes, and aggregates events/metrics—and computes live SLO burn rates.
- **How it works:** Accepts events via REST or Redis Streams consumer (`telemetry-service-group`), scrubs PII keys (`upi_pin`, `otp`, `cvv`, etc.), enforces idempotency, classifies service health (`HEALTHY`/`DEGRADED`/`CRITICAL`), and triggers `ai-engine` on degradation.
- **Problem it solves:** Standardizes messy multi-service telemetry, prevents sensitive data leaks, and turns raw metrics into actionable SLO error budgets.
- **How it is useful:** Any real backend (Python, Node, Go, Java) can send events here to immediately plug into PayPulse AI.

## 5. AI Engine (`services/ai-engine/` · `:8003`)
- **What it is:** Core intelligence microservice owning the `ai_engine` schema. Runs hybrid ML + statistical anomaly detection, event correlation, evidence-grounded RCA, and runbook recommendations.
- **How it works:** Combines **Scikit-learn `IsolationForest` + `StandardScaler`** with **directional Z-scores** across 8 signals, correlates error codes/dependencies/deploys, and matches 5 SRE runbooks (`RB-DB-001`–`RB-UPS-005`). Supports optional `gemini-2.5-flash` / OpenAI-compatible LLM with strict JSON validation and automatic `statistical_deterministic_fallback`.
- **Problem it solves:** Cuts alert noise and reduces triage time from 20–40 minutes to seconds—without hallucinating certainty when evidence is weak.
- **How it is useful:** Stays 100% operational even offline or without an LLM API key.

## 6. Incident Management Service (`services/incident-service/` · `:8004`)
- **What it is:** FastAPI workflow service owning the `incidents` schema. Manages the full incident lifecycle (`DETECTED` → `INVESTIGATING` → `IDENTIFIED` → `REMEDIATION_PENDING` → `RESOLVED`).
- **How it works:** Deduplicates alert storms via `idempotency_key` within a configurable window, enforces a mandatory **human approval gate (`HTTP 409 Conflict`)** before executing simulated recovery, verifies post-recovery health, and generates JSON/Markdown post-incident reports with MTTR.
- **Problem it solves:** Stops duplicate ticket storms, prevents unsafe autonomous infra changes, and automates audit-ready postmortems.
- **How it is useful:** Gives fintech teams compliant human-in-the-loop governance over automated incident response.

## 7. PayPulse MCP Server (`services/mcp-server/`)
- **What it is:** Official Python **FastMCP** server exposing **14 typed tools** + `paypulse://runbooks` resource to AI assistants (Antigravity, Claude Desktop, Cursor, Gemini CLI).
- **How it works:** Translates AI tool calls into scoped HTTP requests strictly against `PAYPULSE_GATEWAY_URL`. Never accesses PostgreSQL directly or executes shell commands.
- **Problem it solves:** Eliminates context-switching during live outages by letting engineers investigate telemetry, RCA, SLOs, and incidents conversationally in their IDE/assistant.
- **How it is useful:** Makes PayPulse AI **agent-native infrastructure** while keeping all API Gateway and `HTTP 409` safety guardrails intact.

## 8. PostgreSQL 16 (`postgres` · `:5432` internal)
- **What it is:** Relational persistence store partitioned into 4 least-privilege schemas (`payments`, `telemetry`, `ai_engine`, `incidents`).
- **How it works:** Initialized with dedicated per-service roles (`paypulse_payment`, `paypulse_telemetry`, `paypulse_ai`, `paypulse_incident`) via `database/init/01-schemas-and-roles.sql` and indexed migrations (`001_initial_tables.sql`).
- **Problem it solves:** Prevents tight database coupling and unauthorized cross-service writes.
- **How it is useful:** Each microservice owns its data cleanly and can evolve or scale independently.

## 9. Redis (`redis` · `:6379` internal)
- **What it is:** Lightweight event bus (Redis Streams) and cache backing asynchronous inter-service communication.
- **How it works:** Carries broker-independent `PayPulseEventEnvelopeV1` events between services (`paypulse:events:payments`, `telemetry`, `ai`, `incidents`).
- **Problem it solves:** Decouples producers from consumers so traffic bursts don't block payment processing.
- **How it is useful:** Swappable later for Kafka or Redpanda without changing business logic.

## 10. Prometheus (`prometheus` · `:9090`)
- **What it is:** Metrics collection and time-series store scraping `/metrics` from all 4 backend microservices every 15 seconds.
- **How it works:** Tracks `http_requests_total`, latency histograms, `payment_transactions_total`, `ai_anomalies_detected_total`, `ai_analysis_duration_seconds`, and `active_incidents_count`.
- **Problem it solves:** Provides self-observability for PayPulse AI itself.
- **How it is useful:** Powers Grafana dashboards and alerting rules in local and Kubernetes deployments.

## 11. Grafana (`grafana` · `:3001`)
- **What it is:** Visualization layer pre-provisioned with Prometheus and Loki datasources plus the 7-panel **PayPulse AI — Platform & SRE Observability** dashboard.
- **How it works:** Auto-loads datasources and dashboard JSON on container startup with zero manual clicking.
- **Problem it solves:** Gives SREs instant visual monitoring of platform RPS, 5xx rates, P95 latency, AI pipeline speed, and memory usage.
- **How it is useful:** Ready out-of-the-box for demos and production ops.

## 12. Loki (`loki` · `:3100`)
- **What it is:** Centralized log aggregation service configured with local TSDB/filesystem storage.
- **How it works:** Integrated directly as a Grafana datasource so logs sit alongside Prometheus metrics.
- **Problem it solves:** Avoids SSHing into containers to hunt through scattered logs.
- **How it is useful:** Enables fast root-cause debugging correlated by service and `correlation_id`.
