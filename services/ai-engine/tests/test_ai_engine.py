"""Comprehensive unit and API tests for PayPulse AI Engine."""

import json
from pathlib import Path

from app.config import Settings
from app.llm.provider import LLMProviderClient
from app.models.ai import TelemetryObservation


async def test_health_ready_and_metrics(test_app):
    client, _ = test_app

    health = await client.get("/health", headers={"X-Correlation-ID": "corr-ai-001"})
    assert health.status_code == 200
    assert health.headers["X-Correlation-ID"] == "corr-ai-001"
    assert health.json()["service"] == "ai-engine"

    ready = await client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"] == "ok"
    assert ready.json()["checks"]["llm_mode"] == "fallback"

    metrics = await client.get("/metrics")
    assert metrics.status_code == 200
    assert "http_requests_total" in metrics.text


async def test_normal_observation_not_flagged_anomalous(test_app):
    client, _ = test_app
    resp = await client.post(
        "/api/v1/ai/anomalies/detect",
        json={
            "service_name": "payment-service",
            "current_observation": {
                "failure_rate": 0.012,
                "transaction_volume": 24,
                "avg_latency_ms": 54.0,
                "p95_latency_ms": 105.0,
                "timeout_rate": 0.002,
                "error_rate": 0.012,
                "availability": 0.998,
                "db_connection_utilization": 0.31,
            },
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["anomaly_detected"] is False
    assert data["severity"] == "LOW"
    assert data["breached_metrics"] == []


async def test_database_saturation_detection_rca_and_schema_validation(test_app):
    client, _ = test_app

    resp = await client.post(
        "/api/v1/ai/analyze",
        json={
            "service_name": "payment-service",
            "correlation_id": "corr-db-sat-1",
            "current_observation": {
                "failure_rate": 0.176,
                "transaction_volume": 35,
                "avg_latency_ms": 540.0,
                "p95_latency_ms": 1680.0,
                "timeout_rate": 0.075,
                "error_rate": 0.176,
                "availability": 0.92,
                "db_connection_utilization": 0.95,
                "cpu_utilization": 0.82,
                "memory_utilization": 0.78,
            },
            "error_codes": ["DB_POOL_EXHAUSTED", "PAYMENT_GATEWAY_TIMEOUT"],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["anomaly"]["anomaly_detected"] is True
    assert body["anomaly"]["severity"] == "CRITICAL"
    assert "db_connection_utilization" in body["anomaly"]["breached_metrics"]
    assert "Database connection saturation" in body["rca"]["probable_root_cause"]
    assert body["rca"]["confidence"] >= 70.0
    assert body["analysis_mode"] == "statistical_deterministic_fallback"
    assert body["simulated_remediation_action"] == "reset_db_connection_pool_and_restore_normal"

    # Validate RCA keys against shared/schemas/ai-rca-output.schema.json
    schema_path = Path(__file__).resolve().parents[3] / "shared/schemas/ai-rca-output.schema.json"
    rca_schema = json.loads(schema_path.read_text())
    for key in rca_schema["required"]:
        assert key in body["rca"]

    # Verify insight was persisted and queryable
    insights = (await client.get("/api/v1/ai/insights?anomaly_only=true")).json()
    assert insights["total"] == 1
    assert insights["items"][0]["correlation_id"] == "corr-db-sat-1"


async def test_upstream_failure_and_recommendations_endpoints(test_app):
    client, _ = test_app

    rca_resp = await client.post(
        "/api/v1/ai/root-cause",
        json={
            "service_name": "payment-service",
            "observation": {
                "failure_rate": 0.38,
                "transaction_volume": 30,
                "avg_latency_ms": 640.0,
                "p95_latency_ms": 1890.0,
                "timeout_rate": 0.14,
                "error_rate": 0.38,
                "availability": 0.78,
                "db_connection_utilization": 0.44,
            },
            "error_codes": ["UPSTREAM_503_UNAVAILABLE", "CLEARING_PARTNER_ERROR"],
        },
    )
    assert rca_resp.status_code == 200
    rca = rca_resp.json()
    assert "Upstream" in rca["probable_root_cause"]
    assert "synthetic-clearing-switch" in rca["affected_services"]

    rec_resp = await client.post(
        "/api/v1/ai/recommendations",
        json={
            "probable_root_cause": rca["probable_root_cause"],
            "service_name": "payment-service",
            "error_codes": ["UPSTREAM_503_UNAVAILABLE"],
        },
    )
    assert rec_resp.status_code == 200
    assert rec_resp.json()["runbook_id"] == "RB-UPS-005"


async def test_weak_evidence_does_not_claim_high_certainty(test_app):
    client, _ = test_app
    # Only transaction_volume shifted mildly without DB/latency/error failure signatures
    resp = await client.post(
        "/api/v1/ai/analyze",
        json={
            "service_name": "payment-service",
            "current_observation": {
                "failure_rate": 0.02,
                "transaction_volume": 140,
                "avg_latency_ms": 75.0,
                "p95_latency_ms": 150.0,
                "timeout_rate": 0.005,
                "error_rate": 0.02,
                "availability": 0.995,
                "db_connection_utilization": 0.40,
            },
        },
    )
    assert resp.status_code == 200
    rca = resp.json()["rca"]
    assert rca["confidence"] < 55.0
    assert len(rca["alternative_causes"]) >= 1


async def test_llm_invalid_json_falls_back_cleanly(test_app, monkeypatch):
    _, coordinator = test_app
    llm = LLMProviderClient(
        Settings(llm_provider="openai_compatible", llm_api_key="dummy-key")
    )

    async def fake_bad_call(*args, **kwargs):
        return "{not valid json"

    monkeypatch.setattr(llm, "_call_provider", fake_bad_call)
    obs = TelemetryObservation(failure_rate=0.25, db_connection_utilization=0.95)
    anomaly = coordinator.detector.detect("payment-service", obs)
    corr = await coordinator.correlator.correlate("payment-service", "corr-llm-fb", obs, anomaly)
    result = await llm.generate_validated_rca("payment-service", obs, anomaly, corr, ["Check DB pool"])
    assert result is None
