# PayPulse AI — Hackathon Demonstration Guide

> **Tagline:** *Detect Early. Diagnose Faster. Keep Payments Running.*

This walkthrough demonstrates the complete autonomous reliability loop on synthetic payment traffic (no real payment rails or production Paytm data).

---

## Automated 13-Step Verification Script

With the Docker Compose stack running:
```bash
GATEWAY_URL=http://localhost:8080 FRONTEND_URL=http://localhost:3000 python3 scripts/verify_e2e.py
```

---

## Interactive UI Demonstration Walkthrough

### 1. Open PayPulse AI
- Navigate to `http://localhost:3000/dashboard` (if using alternate local ports, update Gateway URL in **Settings**).
- Confirm all 9 KPIs load cleanly from live backend APIs.

### 2. Establish Normal Transaction Operations
- Under **Interactive Synthetic Payment Scenarios**, click **Normal Operations**.
- Observe `25` synthetic transactions processed with `~98%+` success rate and low latency (`< 100 ms`).

### 3. Trigger Payment Failure Spike
- Click **Payment Failure Spike** (`failure_spike`).
- Watch **Success Rate** drop and **Average / P95 Latency** climb in real time.

### 4. Generate Abnormal Telemetry
- Navigate to **Infrastructure** (`/infrastructure`) to inspect `payment-service` transitioning to `CRITICAL`, with DB connection utilization spiking to `95%` and normalized telemetry events streaming in.

### 5. Detect Anomaly Using AI Engine
- Open **AI Intelligence** (`/ai-intelligence`) to see the Scikit-learn `IsolationForest` + Z-score anomaly detection result (`anomaly_score`, `max_z_score`, and breached metrics).

### 6. Correlate Logs & Metrics
- Review how the Event Correlation Engine links payment failures, elevated latency, DB pool saturation (`95%`), CPU load (`81%`), and error codes (`DB_POOL_EXHAUSTED`, `PAYMENT_GATEWAY_TIMEOUT`) under the same `correlation_id`.

### 7. Identify Probable Root Cause
- Inspect the AI diagnosis: **Probable Root Cause: `Database connection saturation`** with calibrated confidence, alternative causes (`Downstream API latency & retry amplification`, `Payment gateway timeout spike`), and business impact.

### 8. Verify Automatic Incident Creation
- Navigate to **Incidents** (`/incidents`). Confirm an incident (`INC-...`) was automatically created in status `IDENTIFIED` (deduplicated via `idempotency_key` if triggered multiple times).

### 9. Review Evidence & AI Recommendations
- Click **Inspect** on the incident to open its detail modal showing:
  - Supporting telemetry evidence
  - Matched SRE runbook actions (`RB-DB-001`)
  - Full detection/investigation timeline

### 10. Approve Simulated Remediation (Human-in-the-Loop Gate)
- Notice remediation cannot execute without human sign-off (enforced with HTTP `409` on backend).
- Add an approval comment and click **Approve Simulated Remediation**.
- Confirm status transitions to `REMEDIATION_PENDING` with an immutable actor audit entry.

### 11. Restore Synthetic Payment Service
- Click **Execute Simulated Recovery & Verify**.
- Incident Service executes the safe synthetic recovery action against `payment-service`, switching the simulator back to `normal` operations.

### 12. Verify Recovery
- Confirm the incident transitions to `RESOLVED`, recovery verification reports `Verified: True`, and **Overview** / **Infrastructure** return to healthy baseline metrics.

### 13. Generate Post-Incident Report
- Inside the incident modal (or on **Reports** `/reports`), click **Generate Incident Report** and **Download .md** to export the complete audit report containing MTTR, evidence, approval audit, timeline, and verification summary.
