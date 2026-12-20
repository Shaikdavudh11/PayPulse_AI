# Feature 4: Database Pool & Slow-Query Inspector

## Problem Solved
When payment latency spikes or `DB_POOL_EXHAUSTED` errors occur, blind pod restarts can trigger thundering-herd outages. SREs need instant visibility into connection pool saturation, lock-wait queues, and slow queries before draining stuck sessions.

## API Contracts (`payment-service`)
- **`GET /api/v1/payments/db-diagnostics`** (Gateway: `/api/payments/db-diagnostics`) — Returns `pool_size`, `active_connections`, `idle_in_transaction`, `waiting_requests`, `utilization_pct`, `avg_lock_wait_ms`, `status`, and synthetic `slow_queries`.
- **`POST /api/v1/simulator/db/drain`** (Gateway: `/api/payments/simulator/db/drain`) — Drains stuck idle-in-transaction connections and restores healthy pool utilization.

## Frontend Page
- Dedicated route: **`/db-inspector`** (`frontend/app/db-inspector/page.tsx`)
- Displays live connection pool utilization gauge, KPIs, slow-query & lock table, and one-click **Drain Idle Connections & Reset Pool**.
