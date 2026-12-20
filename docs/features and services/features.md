# PayPulse AI — Features Reference (All 11 Views + Platform Capabilities)

---

## 1. Overview (`/dashboard`)
- **What it is:** Executive SRE command center displaying **9 live KPIs**, interactive scenario controls, latency trend chart, transaction status distribution, recent incidents, and AI diagnoses.
- **How it works:** Polls Payment, Telemetry, AI Engine, and Incident APIs every 5 seconds via Nginx Gateway.
- **Problem it solves:** Replaces fragmented dashboards with one real-time health snapshot.
- **How it is useful:** Ideal landing screen for daily ops and live hackathon demos.

## 2. Payment Monitoring (`/payments`)
- **What it is:** Real-time synthetic transaction explorer with status/scenario filters and an error-code breakdown chart.
- **How it works:** Queries paginated transactions (`GET /api/payments`) and aggregated failure signatures (`GET /api/payments/statistics`).
- **Problem it solves:** Makes it easy to spot which error codes (`DB_POOL_EXHAUSTED`, `UPSTREAM_503_UNAVAILABLE`) and payment methods are failing.
- **How it is useful:** Speeds up payment-rail triage during spikes.

## 3. SLO & Error Budget (`/slo`)
- **What it is:** Live Service Level Objective tracker with configurable availability (`99.0%–99.9%`) and P95 latency targets (`150–500 ms`), error budget remaining gauge, burn-rate trend chart, and automatic **Deployment Freeze** banner.
- **How it works:** Calls `GET /api/telemetry/slo`; triggers `deployment_frozen: true` when `burn_rate >= 6.0x` or budget remaining `<= 10%`.
- **Problem it solves:** Eliminates alert fatigue from static thresholds and prevents shipping risky releases during active degradation.
- **How it is useful:** Gives fintech teams objective, SLA-aligned release governance.

## 4. Deployments & Canary Rollback (`/deployments`)
- **What it is:** Release simulator and rollback control plane tracking active/previous versions and deployment audit history.
- **How it works:** `POST /api/payments/simulator/deploy` emits a `deployment` telemetry event and injects a regression; `POST /api/payments/simulator/rollback` restores the previous version and `normal` traffic.
- **Problem it solves:** Most production outages are caused by bad deploys—this links regressions directly to release versions/commits and enables instant rollback.
- **How it is useful:** Cuts rollback time from minutes to a single click.

## 5. DB Pool & Slow-Query Inspector (`/db-inspector`)
- **What it is:** `pg_stat_activity`-style diagnostics view displaying connection pool utilization (`active / pool_size`), idle-in-transaction sessions, waiting requests, lock-wait times, and slow queries.
- **How it works:** Calls `GET /api/payments/db-diagnostics` and offers **Drain Idle Connections & Reset Pool** (`POST /api/payments/simulator/db/drain`).
- **Problem it solves:** Prevents blind pod restarts during DB exhaustion by showing the exact blocking queries and lock waits first.
- **How it is useful:** Lets SREs diagnose and safely relieve database bottlenecks.

## 6. AI Intelligence (`/ai-intelligence`)
- **What it is:** Explainable AI diagnostics view displaying anomaly scores, breached metrics, probable root cause, confidence %, supporting evidence, alternative causes, and runbook actions.
- **How it works:** Shows persisted insights from `ai-engine` (`IsolationForest` + Z-score + optional LLM with deterministic fallback) and includes an **Analyze Current Payment Snapshot** button.
- **Problem it solves:** Turns raw metric spikes into evidence-backed root cause hypotheses without black-box guessing.
- **How it is useful:** Accelerates root-cause identification for both junior and senior SREs.

## 7. Incidents (`/incidents`)
- **What it is:** Filterable incident queue and detail modal showing full timeline, evidence, AI recommendations, **Approve Simulated Remediation**, and **Execute Simulated Recovery & Verify**.
- **How it works:** Calls `/api/incidents/*`; strictly blocks unapproved remediation with `HTTP 409 Conflict` and records an immutable approval audit trail.
- **Problem it solves:** Enforces safe, auditable human-in-the-loop incident handling without duplicate alert storms.
- **How it is useful:** Meets fintech governance requirements while cutting MTTR dramatically.

## 8. Infrastructure (`/infrastructure`)
- **What it is:** Live service health cards (`HEALTHY` / `DEGRADED` / `CRITICAL`), CPU/memory/DB pool utilization chart, and normalized telemetry event stream.
- **How it works:** Queries `GET /api/telemetry/services`, `/api/telemetry/metrics`, and `/api/telemetry/events`.
- **Problem it solves:** Reveals resource saturation and correlated events alongside payment metrics.
- **How it is useful:** Helps engineers quickly separate app-code errors from infrastructure exhaustion.

## 9. MCP Agent Hub (`/mcp`)
- **What it is:** Interactive **Model Context Protocol** console listing read-only vs guarded action tools, a live **Run** button for testing any tool against the Gateway, and a copyable `mcp_config.json` snippet.
- **How it works:** Executes the exact same gateway endpoints exposed by `services/mcp-server/` so judges can see real MCP tool responses inside the UI or connect Antigravity/Claude/Cursor.
- **Problem it solves:** Bridges AI coding/SRE assistants securely to live operational infrastructure.
- **How it is useful:** Turns PayPulse AI into an agent-native platform ready for conversational incident response.

## 10. Reports (`/reports`)
- **What it is:** Post-incident report viewer and Markdown exporter (`.md` download).
- **How it works:** Calls `GET /api/incidents/{id}/report` and renders MTTR, approval audit, recovery verification, supporting evidence, and full timeline.
- **Problem it solves:** Eliminates manual postmortem writing after stressful outages.
- **How it is useful:** Provides instant audit-ready documentation for teams and compliance.

## 11. Settings (`/settings`)
- **What it is:** Runtime configuration page for the Nginx API Gateway URL, SRE operator identity (used in approval audits), and live 4-service Gateway route diagnostics.
- **How it works:** Persists preferences in `localStorage` and probes `/api/payments/*`, `/api/telemetry/*`, `/api/ai/*`, and `/api/incidents/*`.
- **Problem it solves:** Makes switching between default (`:8080`) and custom (`:18080`) ports or diagnosing connectivity effortless.
- **How it is useful:** Zero-rebuild troubleshooting during demos and multi-environment deployments.

---

## DevOps & Platform Capabilities
- **GitHub Actions CI/CD (`.github/workflows/`):** 6 independent path-filtered workflows running lint, tests, `pip-audit`/`npm audit`, Trivy container scans, immutable SHA GHCR pushes, health-verified rollouts, and rollback.
- **Kubernetes (`infrastructure/kubernetes/`):** Kustomize `base`, `dev`, and `prod` overlays with Deployments, StatefulSets, PVCs, HPAs, Ingress, and NetworkPolicies.
- **Terraform (`infrastructure/terraform/`):** 5 reusable modules (`networking`, `container_registry`, `database`, `container_hosting`, `monitoring`) plus an `aws-example` environment with zero hardcoded credentials.
