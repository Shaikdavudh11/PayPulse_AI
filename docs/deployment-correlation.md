# Feature 2: Change-Correlation & Canary Rollback

## Problem Solved
Most production outages stem from recent releases or config changes. Without deployment correlation, SREs spend critical minutes diagnosing *what* changed before initiating a rollback.

## API Contracts (`payment-service`)
- **`GET /api/v1/simulator/deployments`** (Gateway: `/api/payments/simulator/deployments`) — Active release version and full deploy/rollback timeline.
- **`POST /api/v1/simulator/deploy`** — Simulates rolling out a release (e.g. `v2.4.1`), emits a `deployment` telemetry event, and triggers the configured scenario.
- **`POST /api/v1/simulator/rollback`** — Rolls back to the previous stable version (e.g. `v2.4.0`), restores `normal` traffic, and emits a recovery `deployment` telemetry event.

## Frontend Page
- Dedicated route: **`/deployments`** (`frontend/app/deployments/page.tsx`)
- Includes active release badge, **Simulate Bad Release (`v2.4.1`)** controls, one-click **Rollback to Previous Stable Release**, and full deployment audit history.
