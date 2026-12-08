"""Comprehensive unit and API tests for PayPulse AI Incident Service."""


async def test_health_ready_and_metrics(test_app):
    client, _ = test_app

    health = await client.get("/health", headers={"X-Correlation-ID": "corr-inc-001"})
    assert health.status_code == 200
    assert health.headers["X-Correlation-ID"] == "corr-inc-001"
    assert health.json()["service"] == "incident-service"

    ready = await client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"] == "ok"

    metrics = await client.get("/metrics")
    assert metrics.status_code == 200
    assert "http_requests_total" in metrics.text


async def test_incident_creation_deduplication_and_approval_gate(test_app, monkeypatch):
    client, workflow = test_app

    payload = {
        "title": "CRITICAL: Database connection saturation on payment-service",
        "severity": "CRITICAL",
        "affected_services": ["payment-service", "synthetic-ledger-db"],
        "probable_root_cause": "Database connection saturation",
        "supporting_evidence": ["db_connection_utilization at 95%", "DB_POOL_EXHAUSTED"],
        "ai_recommendations": ["Inspect active connections", "Reset connection pool"],
        "confidence": 88.5,
        "business_impact": "18% of synthetic payments failing",
        "simulated_remediation_action": "reset_db_connection_pool_and_restore_normal",
        "correlation_id": "corr-flow-1",
        "idempotency_key": "payment-service:database_saturation",
        "ai_analysis_id": "AI-TEST001",
    }

    r1 = await client.post("/api/v1/incidents", json=payload)
    assert r1.status_code == 201
    inc = r1.json()
    inc_id = inc["incident_id"]
    assert inc["status"] == "IDENTIFIED"
    assert len(inc["timeline"]) == 3

    # Duplicate within dedup window merges evidence instead of creating new incident
    payload2 = dict(payload)
    payload2["supporting_evidence"] = ["p95_latency_ms at 1850ms"]
    payload2["correlation_id"] = "corr-flow-2"
    r2 = await client.post("/api/v1/incidents", json=payload2)
    assert r2.status_code == 200
    assert r2.json()["incident_id"] == inc_id
    assert "p95_latency_ms at 1850ms" in r2.json()["supporting_evidence"]

    # Attempting remediation WITHOUT human approval must fail with 409
    unapproved = await client.post(f"/api/v1/incidents/{inc_id}/remediate", json={"executed_by": "sre-alice"})
    assert unapproved.status_code == 409

    # Approve remediation
    approved = await client.post(
        f"/api/v1/incidents/{inc_id}/approve",
        json={"approved_by": "sre-alice", "comment": "Safe synthetic pool reset approved."},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "REMEDIATION_PENDING"
    assert approved.json()["approved_by"] == "sre-alice"

    # Mock simulated recovery call against payment-service
    async def fake_recovery(corr, action):
        return {
            "action": action,
            "payment_service_restored": True,
            "verified": True,
            "telemetry_status": "HEALTHY",
            "post_recovery_statistics": {"active_scenario": "normal", "success_rate": 99.0},
            "summary": "Restored synthetic payment-service to normal (99.0% success).",
            "executed_at": "2026-12-08T14:35:00Z",
        }

    monkeypatch.setattr(workflow, "_execute_simulated_recovery", fake_recovery)

    remediated = await client.post(
        f"/api/v1/incidents/{inc_id}/remediate",
        json={"executed_by": "sre-alice", "notes": "Executed pool reset & verified."},
    )
    assert remediated.status_code == 200
    res_body = remediated.json()
    assert res_body["status"] == "RESOLVED"
    assert res_body["remediation_details"]["verified"] is True

    # Verify JSON and Markdown post-incident reports
    report_json = await client.get(f"/api/v1/incidents/{inc_id}/report")
    assert report_json.status_code == 200
    rj = report_json.json()
    assert rj["recovery_verified"] is True
    assert rj["approval_audit"]["approved_by"] == "sre-alice"

    report_md = await client.get(f"/api/v1/incidents/{inc_id}/report?format=markdown")
    assert report_md.status_code == 200
    assert f"Post-Incident Report ({inc_id})" in report_md.text
    assert "Database connection saturation" in report_md.text
