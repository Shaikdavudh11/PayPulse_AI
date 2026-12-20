# Feature 1: SLO & Error Budget Burn-Rate Engine

## Problem Solved
Static threshold alerts ("failure rate > 5%") miss slow-bleed degradations and cause alert fatigue. Fintech SRE teams manage reliability using **SLOs** (Service Level Objectives) and **Error Budgets**, automatically freezing risky releases when the error budget burns too fast.

## API Contract (`telemetry-service`)
- **`GET /api/v1/telemetry/slo`** (Gateway: `GET /api/telemetry/slo`)
  - Query params: `service` (default `payment-service`), `availability_target` (default `99.5`), `p95_latency_target_ms` (default `250`), `window_minutes` (default `60`).
  - Returns: `current_success_rate_pct`, `avg_p95_latency_ms`, `latency_slo_met`, `error_budget_consumed_pct`, `error_budget_remaining_pct`, `burn_rate`, `slo_status` (`HEALTHY` | `WARNING_BURN` | `CRITICAL_BURN`), `deployment_frozen` (`true` when `burn_rate >= 6.0` or `remaining_pct <= 10.0`), `recommendation`, and `history`.

## Frontend Page
- Dedicated route: **`/slo`** (`frontend/app/slo/page.tsx`)
- Shows live Error Budget remaining bar, Burn Rate multiplier, Latency SLO compliance, automatic **`DEPLOYMENT FREEZE ACTIVE`** banner, and a Recharts burn-rate history chart.
