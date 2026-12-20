"""Comprehensive unit and API tests for PayPulse AI Telemetry Service."""

import uuid


async def test_health_ready_and_metrics(test_app):
    client, _ = test_app

    health = await client.get("/health", headers={"X-Correlation-ID": "corr-tel-001"})
    assert health.status_code == 200
    assert health.headers["X-Correlation-ID"] == "corr-tel-001"
    assert health.json()["service"] == "telemetry-service"

    ready = await client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"] == "ok"

    metrics = await client.get("/metrics")
    assert metrics.status_code == 200
    assert "http_requests_total" in metrics.text


async def test_ingest_payment_envelope_idempotency_and_pii_redaction(test_app):
    client, _ = test_app
    event_id = str(uuid.uuid4())
    envelope = {
        "event_id": event_id,
        "event_type": "payment.transaction.completed",
        "schema_version": "1.0.0",
        "timestamp": "2026-12-08T14:25:00Z",
        "source_service": "payment-service",
        "correlation_id": "corr-pay-900",
        "idempotency_key": "pay-TXN-042-00000001",
        "payload": {
            "transaction_ref": "TXN-042-00000001",
            "amount": 1250.5,
            "currency": "INR",
            "payment_method": "SYNTHETIC_UPI",
            "status": "FAILED",
            "error_code": "DB_POOL_EXHAUSTED",
            "latency_ms": 910.4,
            "scenario": "failure_spike",
            "merchant_category": "E-Commerce",
            "upstream_dependency": "synthetic-ledger-db",
            "upi_pin": "1234",
            "otp": "999888",
        },
    }

    r1 = await client.post("/api/v1/telemetry/events", json=envelope)
    assert r1.status_code == 201
    body = r1.json()
    assert body["category"] == "payment"
    assert body["severity"] == "ERROR"
    assert body["payload"]["upi_pin"] == "[REDACTED]"
    assert body["payload"]["otp"] == "[REDACTED]"

    # Re-posting same event_id must be idempotent
    r2 = await client.post("/api/v1/telemetry/events", json=envelope)
    assert r2.status_code == 201
    assert r2.json()["id"] == body["id"]

    # Query back by correlation_id
    listed = (await client.get("/api/v1/telemetry/events?correlation_id=corr-pay-900")).json()
    assert listed["total"] == 1
    assert listed["items"][0]["service_name"] == "payment-service"


async def test_ingest_metrics_aggregation_and_service_health(test_app):
    client, _ = test_app

    healthy_metric = {
        "service_name": "auth-gateway",
        "correlation_id": "corr-m-1",
        "metrics": {
            "failure_rate": 0.005,
            "avg_latency_ms": 42.0,
            "p95_latency_ms": 88.0,
            "timeout_rate": 0.001,
            "db_connection_utilization": 0.25,
            "cpu_utilization": 0.22,
            "memory_utilization": 0.40,
            "availability": 1.0,
            "transaction_volume": 120,
        },
        "tags": {"scenario": "normal"},
    }
    critical_metric = {
        "event_type": "telemetry.metric.ingested",
        "source_service": "payment-service",
        "correlation_id": "corr-m-2",
        "payload": {
            "service_name": "payment-service",
            "metrics": {
                "failure_rate": 0.22,
                "avg_latency_ms": 740.0,
                "p95_latency_ms": 1820.0,
                "timeout_rate": 0.08,
                "db_connection_utilization": 0.96,
                "cpu_utilization": 0.84,
                "memory_utilization": 0.79,
                "availability": 0.89,
                "transaction_volume": 60,
            },
            "tags": {"scenario": "failure_spike"},
        },
    }

    assert (await client.post("/api/v1/telemetry/metrics", json=healthy_metric)).status_code == 201
    assert (await client.post("/api/v1/telemetry/metrics", json=critical_metric)).status_code == 201

    metrics_res = (await client.get("/api/v1/telemetry/metrics?service=payment-service")).json()
    assert metrics_res["total"] == 1
    assert metrics_res["aggregated_summary"]["max_p95_latency_ms"] == 1820.0
    assert metrics_res["aggregated_summary"]["total_volume"] == 60

    services_res = (await client.get("/api/v1/telemetry/services")).json()
    assert services_res["total_services"] == 2
    by_name = {s["service_name"]: s for s in services_res["services"]}
    assert by_name["auth-gateway"]["status"] == "HEALTHY"
    assert by_name["payment-service"]["status"] == "CRITICAL"
    assert by_name["payment-service"]["active_scenario"] == "failure_spike"

    # Verify SLO burn-rate endpoint
    slo_res = await client.get("/api/v1/telemetry/slo?service=payment-service")
    assert slo_res.status_code == 200
    slo = slo_res.json()
    assert slo["service_name"] == "payment-service"
    assert slo["burn_rate"] >= 6.0
    assert slo["deployment_frozen"] is True
    assert slo["slo_status"] == "CRITICAL_BURN"
    assert len(slo["history"]) == 1
