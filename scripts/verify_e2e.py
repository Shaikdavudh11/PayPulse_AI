#!/usr/bin/env python3
"""End-to-end integration test against the live Docker Compose stack via Nginx Gateway."""

import json
import os
import time
import urllib.error
import urllib.request

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://127.0.0.1:8080")
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://127.0.0.1:3000")

# Bypass host HTTP proxies for localhost checks
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_json(url: str, method: str = "GET", body: dict | None = None, corr_id: str = "e2e-verify") -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "X-Correlation-ID": corr_id,
        },
    )
    try:
        with OPENER.open(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def main() -> None:
    print("1. Checking Gateway & Frontend health...")
    code, gw = http_json(f"{GATEWAY_URL}/health")
    assert code == 200 and gw["status"] == "healthy", f"Gateway unhealthy: {gw}"

    for svc_health in ("/api/payments/health", "/api/telemetry/health", "/api/ai/health", "/api/incidents/health"):
        c, h = http_json(f"{GATEWAY_URL}{svc_health}")
        assert c == 200 and h["status"] == "healthy", f"Health failed for {svc_health}: {h}"

    with OPENER.open(f"{FRONTEND_URL}/dashboard", timeout=10) as resp:
        assert resp.status == 200, "Frontend /dashboard failed"

    print("2. Establishing normal baseline transactions...")
    c, normal = http_json(
        f"{GATEWAY_URL}/api/payments/simulator/scenarios/normal",
        method="POST",
        body={"seed": 42, "immediate_batch": 20},
        corr_id="e2e-normal-1",
    )
    assert c == 200 and normal["active_scenario"] == "normal"

    print("3. Triggering failure_spike scenario through Gateway...")
    c, spike = http_json(
        f"{GATEWAY_URL}/api/payments/simulator/scenarios/failure_spike",
        method="POST",
        body={"seed": 42, "immediate_batch": 25},
        corr_id="e2e-spike-1",
    )
    assert c == 200 and spike["active_scenario"] == "failure_spike"

    time.sleep(2.0)

    print("4. Verifying Telemetry Service captured degradation...")
    c, svcs = http_json(f"{GATEWAY_URL}/api/telemetry/services")
    assert c == 200 and svcs["total_services"] >= 1
    pay_svc = next((s for s in svcs["services"] if s["service_name"] == "payment-service"), None)
    assert pay_svc is not None and pay_svc["status"] == "CRITICAL", f"Unexpected service status: {pay_svc}"

    print("5. Verifying AI Engine anomaly detection & RCA...")
    c, insights = http_json(f"{GATEWAY_URL}/api/ai/insights?anomaly_only=true&limit=5")
    assert c == 200 and insights["total"] >= 1, f"Expected AI anomaly insights: {insights}"
    assert "Database connection saturation" in insights["items"][0]["probable_root_cause"]

    print("6. Verifying Incident Service auto-created incident & enforcing approval gate...")
    c, inc_list = http_json(f"{GATEWAY_URL}/api/incidents?limit=5")
    assert c == 200 and inc_list["total"] >= 1
    inc_id = inc_list["items"][0]["incident_id"]

    # Pre-approval remediate must fail with 409
    c, _ = http_json(f"{GATEWAY_URL}/api/incidents/{inc_id}/remediate", method="POST", body={"executed_by": "e2e-bot"})
    assert c == 409, f"Expected 409 before approval, got {c}"

    print(f"7. Approving & executing simulated remediation for {inc_id}...")
    c, approved = http_json(
        f"{GATEWAY_URL}/api/incidents/{inc_id}/approve",
        method="POST",
        body={"approved_by": "sre-guardian", "comment": "E2E verified approval"},
    )
    assert c == 200 and approved["status"] == "REMEDIATION_PENDING"

    c, remediated = http_json(
        f"{GATEWAY_URL}/api/incidents/{inc_id}/remediate",
        method="POST",
        body={"executed_by": "sre-guardian"},
    )
    assert c == 200 and remediated["status"] == "RESOLVED"
    assert remediated["remediation_details"]["verified"] is True

    print("8. Verifying recovery & post-incident report...")
    c, sim_status = http_json(f"{GATEWAY_URL}/api/payments/simulator/status")
    assert c == 200 and sim_status["active_scenario"] == "normal"

    c, report = http_json(f"{GATEWAY_URL}/api/incidents/{inc_id}/report")
    assert c == 200 and report["recovery_verified"] is True

    print(f"E2E INTEGRATION PASSED: {inc_id} resolved & verified (MTTR={report['mttr_seconds']}s)")


if __name__ == "__main__":
    main()
