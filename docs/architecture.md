# PayPulse AI — System Architecture & Service Boundaries

> **Intelligent Payment Reliability & Incident Response Platform**  
> **Team:** SRE Guardians | **Tagline:** *Detect Early. Diagnose Faster. Keep Payments Running.*

---

## 1. Architectural Principles

PayPulse AI is built as a **modular microservices platform** with strict service boundaries:

- **Single Monorepo, Independent Services:** Each application service lives in its own directory (`frontend/`, `services/*`) with independent dependencies, Dockerfiles, health checks, test suites, and CI/CD workflows.
- **No Shared Business Logic or Cross-Service DB Writes:** Services communicate strictly over versioned REST APIs and broker-independent event contracts (backed initially by Redis Streams).
- **Schema-Isolated PostgreSQL Ownership:** A single PostgreSQL cluster hosts logical schemas (`payments`, `telemetry`, `incidents`, `ai_engine`) with per-service least-privilege credentials. No service reads or writes another service's schema directly.
- **Gateway-Only Public Exposure:** External and frontend traffic enters exclusively through the **Nginx API Gateway** (`:8080`). Internal microservice ports (`8001–8004`) are private to the cluster/Docker network.
- **Safety & Determinism:** All payment transactions are synthetic. LLM outputs are strictly JSON-schema-validated, never execute infrastructure commands directly, and gracefully degrade to statistical + deterministic RCA when no LLM provider is configured or reachable.

---

## 2. High-Level System Architecture

```mermaid
flowchart LR
    User["SRE / Operator Browser"] -->|"HTTP :3000"| FE["Frontend (Next.js + TS)"]
    FE -->|"/api/* :8080"| GW["API Gateway (Nginx)"]

    GW -->|"/api/payments/*"| PAY["Payment Service (:8001)"]
    GW -->|"/api/telemetry/*"| TEL["Telemetry Service (:8002)"]
    GW -->|"/api/ai/*"| AI["AI Engine (:8003)"]
    GW -->|"/api/incidents/*"| INC["Incident Service (:8004)"]

    PAY -->|"payments schema"| PG[("PostgreSQL")]
    TEL -->|"telemetry schema"| PG
    AI -->|"ai_engine schema"| PG
    INC -->|"incidents schema"| PG

    PAY -->|"payment.transaction.completed"| RS[("Redis / Streams")]
    RS -->|"consume"| TEL
    TEL -->|"telemetry.metric.aggregated"| RS
    RS -->|"consume"| AI
    AI -->|"ai.rca.completed"| RS
    RS -->|"consume"| INC

    AI -.->|"Optional Validated JSON"| LLM["Configurable LLM"]
    INC -->|"Simulated Remediation"| PAY
```

---

## 3. Service Boundaries & Ownership

| Service | Port | Owned Schema | Primary Responsibilities | Upstream Dependencies |
| :--- | :--- | :--- | :--- | :--- |
| **Frontend** (`frontend/`) | `3000` | None | Enterprise SaaS UI (7 sections), Recharts visualizations, scenario controls, incident approvals | API Gateway (`:8080`) |
| **API Gateway** (`infrastructure/nginx/`) | `8080` | None | Reverse proxy, path routing, rate limiting, request limits, timeouts, `X-Correlation-ID` injection/forwarding | Payment, Telemetry, AI Engine, Incident |
| **Payment Service** (`services/payment-service/`) | `8001` | `payments` | Synthetic payment generator, 5 deterministic demo scenarios, transaction stats, synthetic recovery hook | PostgreSQL, Redis Streams, Telemetry REST fallback |
| **Telemetry Service** (`services/telemetry-service/`) | `8002` | `telemetry` | Event/metric ingestion, validation, normalization, time-series aggregation, service health tracking | PostgreSQL, Redis Streams, AI Engine trigger |
| **AI Engine** (`services/ai-engine/`) | `8003` | `ai_engine` | Statistical/ML anomaly detection (Scikit-learn), event correlation, deterministic + LLM RCA, runbook recommendations | PostgreSQL, Redis Streams, Telemetry Service, Configurable LLM |
| **Incident Service** (`services/incident-service/`) | `8004` | `incidents` | Deduplicated incident creation, lifecycle state machine, human approval workflow, simulated remediation, report generation | PostgreSQL, Redis Streams, Payment Service, Telemetry Service |

---

## 4. Event-Driven Pipeline & Contracts

All asynchronous events use the broker-independent `PayPulseEventEnvelopeV1` defined in [event-envelope-v1.schema.json](file:///Users/shaik/Desktop/DevOpsProjects/PayPulse_AI/shared/events/event-envelope-v1.schema.json):

```json
{
  "event_id": "uuid",
  "event_type": "payment.transaction.completed",
  "schema_version": "1.0.0",
  "timestamp": "2026-12-08T14:00:00Z",
  "source_service": "payment-service",
  "correlation_id": "corr-abc-123",
  "idempotency_key": "idem-xyz-789",
  "payload": {}
}
```

### Event Flow Sequence

```mermaid
sequenceDiagram
    participant PAY as Payment Service
    participant BUS as Redis Streams Bus
    participant TEL as Telemetry Service
    participant AI as AI Engine
    participant INC as Incident Service

    PAY->>BUS: payment.transaction.completed (correlation_id)
    BUS->>TEL: Consume & normalize payment + infra metrics
    TEL->>BUS: telemetry.metric.aggregated
    BUS->>AI: Trigger anomaly detection + correlation + RCA
    AI->>BUS: ai.rca.completed (validated JSON)
    BUS->>INC: Create/update incident (idempotency deduplication)
```

### Reliability & Deduplication Rules
- **Bounded Retries & Timeouts:** Every inter-service HTTP call uses explicit connect/read timeouts (e.g., 5s/10s) and bounded exponential backoff (max 3 attempts).
- **Idempotency:** Incident creation uses an `idempotency_key` + configurable deduplication window (`INCIDENT_DEDUP_WINDOW_SECONDS=300`) to prevent alert storms from creating duplicate incidents.
- **Transport Abstraction:** Producers and consumers interact with a lightweight `EventBus` interface so Redis Streams can be swapped for Kafka/NATS later without altering business logic.

---

## 5. Incident Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> DETECTED: Anomaly + RCA received
    DETECTED --> INVESTIGATING: Triage / correlation attached
    INVESTIGATING --> IDENTIFIED: Probable root cause confirmed
    IDENTIFIED --> REMEDIATION_PENDING: Operator approves remediation
    REMEDIATION_PENDING --> RESOLVED: Synthetic recovery & telemetry verified
```

Human approval (`POST /api/v1/incidents/{id}/approve`) is strictly enforced before `POST /api/v1/incidents/{id}/remediate` executes simulated recovery against `payment-service`.

---

## 6. Observability & Security Architecture

### Observability Stack
- **Prometheus:** Scrapes `/metrics` from all 4 Python microservices (`http_requests_total`, `http_request_duration_seconds`, `ai_analysis_duration_seconds`, `ai_anomalies_detected_total`, `incident_processing_duration_seconds`).
- **Grafana:** Provisioned dashboards for platform health, per-service latency/error rates, infrastructure utilization, and AI engine performance.
- **Loki + Promtail:** Centralized structured JSON log aggregation indexed by `service` and `correlation_id`.
- **OpenTelemetry:** End-to-end trace propagation via W3C `traceparent` and `X-Correlation-ID`.

### Security Controls
- Non-root container users (`USER appuser`) across all Dockerfiles.
- Nginx rate limiting, body size limits (`1m`), and security headers (`X-Content-Type-Options`, `X-Frame-Options`).
- JWT / API-key authentication middleware with role-based access (`viewer`, `operator`, `admin`) and immutable audit logging on incident approvals/remediations.
- Zero real payment rails, zero UPI PIN/OTP collection, environment-only secret injection.

---

## 7. Phased Implementation Plan

| Phase | Scope | Key Verification Gate |
| :--- | :--- | :--- |
| **Phase 1** | Architecture, monorepo layout, shared JSON schemas, API contracts | Schema validation + clean repo structure + initial commit |
| **Phase 2** | Payment Service (simulator, 5 scenarios, SQLAlchemy, unit tests) | `pytest` passes; `/health`, `/ready`, simulator & stats APIs verified |
| **Phase 3** | Telemetry Service (ingestion, normalization, aggregation, OpenTelemetry) | `pytest` passes; consumes payment events & serves metrics/services |
| **Phase 4** | AI Engine (Scikit-learn anomaly detection, correlation, RCA, runbooks, LLM + fallback) | `pytest` passes; detects injected failure spikes & outputs valid RCA JSON |
| **Phase 5** | Incident Service (lifecycle state machine, dedup, approval, remediation, reports) | `pytest` passes; auto-creates incidents, requires approval, verifies recovery |
| **Phase 6** | Frontend (Next.js, Tailwind, Recharts, 7 views, Gateway API client) | `npm run build` & lint pass; zero direct DB/internal port usage |
| **Phase 7** | Nginx Gateway, DB migrations/init, Dockerfiles, root `docker-compose.yml` | Full stack boots via `docker compose up --build`, all health checks green |
| **Phase 8** | Prometheus, Grafana, Loki, OpenTelemetry, security docs, GitHub Actions CI/CD | Dashboards provisioned, CI workflows validated, security audit documented |
| **Phase 9** | Kubernetes manifests (`base/` & `overlays/`), HPA, NetworkPolicies, Terraform modules | `kubectl kustomize` / manifest validation + `terraform validate` |
| **Phase 10** | End-to-end hackathon demo walkthrough, docs finalization, acceptance check | Full 13-step hackathon demo verified live against Docker Compose |
