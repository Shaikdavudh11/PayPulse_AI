# PayPulse AI — API Contracts & Endpoint Reference

All client requests enter through the **Nginx API Gateway** (`http://localhost:8080`) and carry `X-Correlation-ID` for end-to-end tracing.

---

## 1. Gateway Routing Table

| Gateway Path | Target Upstream | Rewrite / Target Path |
| :--- | :--- | :--- |
| `/api/payments/*` | `payment-service:8001` | `/api/v1/payments/*` or `/api/v1/simulator/*` (mapped explicitly in Nginx) |
| `/api/telemetry/*` | `telemetry-service:8002` | `/api/v1/telemetry/*` |
| `/api/ai/*` | `ai-engine:8003` | `/api/v1/ai/*` |
| `/api/incidents/*` | `incident-service:8004` | `/api/v1/incidents/*` |

---

## 2. Standard Cross-Service Contracts

### Health & Readiness (`GET /health`, `GET /ready`)
Validated against [health-status.schema.json](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/shared/schemas/health-status.schema.json):
```json
{
  "status": "ready",
  "service": "payment-service",
  "version": "1.0.0",
  "timestamp": "2026-12-08T14:00:00Z",
  "checks": {
    "database": "ok",
    "redis": "ok"
  }
}
```

### Standard Error Envelope
Validated against [error-response.schema.json](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/shared/schemas/error-response.schema.json):
```json
{
  "error_code": "VALIDATION_ERROR",
  "message": "Invalid scenario name requested.",
  "correlation_id": "corr-12345678",
  "timestamp": "2026-12-08T14:00:00Z",
  "details": null
}
```

---

## 3. Payment Service (`:8001`)

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Liveness probe |
| `GET` | `/ready` | Readiness probe (DB + Redis connectivity) |
| `GET` | `/metrics` | Prometheus metrics |
| `GET` | `/api/v1/payments` | Paginated synthetic transactions (`status`, `scenario`, `limit`, `offset`) |
| `GET` | `/api/v1/payments/statistics` | Aggregated totals, success rate, avg latency, P95 latency, error breakdown |
| `POST` | `/api/v1/simulator/start` | Start continuous deterministic synthetic transaction stream |
| `POST` | `/api/v1/simulator/stop` | Stop synthetic transaction stream |
| `POST` | `/api/v1/simulator/scenarios/{scenario}` | Activate scenario: `normal`, `failure_spike`, `high_latency`, `service_outage`, `upstream_failure` |
| `GET` | `/api/v1/simulator/status` | Current simulator state, active scenario, seed, RPS, emitted count |

---

## 4. Telemetry Service (`:8002`)

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Liveness probe |
| `GET` | `/ready` | Readiness probe |
| `GET` | `/metrics` | Prometheus metrics |
| `POST` | `/api/v1/telemetry/events` | Ingest payment, log, deployment, or trace event |
| `POST` | `/api/v1/telemetry/metrics` | Ingest service/infrastructure metric snapshot |
| `GET` | `/api/v1/telemetry/metrics` | Query historical aggregated time-series metrics (`service`, `window_minutes`) |
| `GET` | `/api/v1/telemetry/services` | Current health & saturation snapshot per tracked service |
| `GET` | `/api/v1/telemetry/events` | Query normalized telemetry events (`category`, `severity`, `correlation_id`, `limit`) |

---

## 5. AI Engine (`:8003`)

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Liveness probe |
| `GET` | `/ready` | Readiness probe |
| `GET` | `/metrics` | Prometheus metrics |
| `POST` | `/api/v1/ai/analyze` | Run full pipeline: anomaly detection -> correlation -> RCA -> recommendations |
| `POST` | `/api/v1/ai/anomalies/detect` | Run Scikit-learn + z-score anomaly detection on metric window |
| `POST` | `/api/v1/ai/root-cause` | Run evidence-grounded RCA (LLM + deterministic fallback) |
| `POST` | `/api/v1/ai/recommendations` | Retrieve runbook-backed recovery steps for a diagnosed cause |
| `GET` | `/api/v1/ai/insights` | List recent AI analyses, anomaly scores, and RCA summaries |

All RCA responses strictly conform to [ai-rca-output.schema.json](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/shared/schemas/ai-rca-output.schema.json).

---

## 6. Incident Service (`:8004`)

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Liveness probe |
| `GET` | `/ready` | Readiness probe |
| `GET` | `/metrics` | Prometheus metrics |
| `GET` | `/api/v1/incidents` | List incidents filtered by `status` or `severity` |
| `GET` | `/api/v1/incidents/{id}` | Full incident details including timeline, evidence, and recommendations |
| `POST` | `/api/v1/incidents` | Create incident (idempotent via `idempotency_key`) |
| `PATCH` | `/api/v1/incidents/{id}` | Update status, resolution notes, or attach evidence |
| `POST` | `/api/v1/incidents/{id}/approve` | Record human SRE approval (`approved_by`, `comment`) |
| `POST` | `/api/v1/incidents/{id}/remediate` | Execute simulated remediation (requires prior approval) & verify recovery |
| `GET` | `/api/v1/incidents/{id}/report` | Generate structured JSON/Markdown post-incident report |
