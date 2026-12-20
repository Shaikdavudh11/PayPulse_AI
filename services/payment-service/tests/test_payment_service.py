"""Comprehensive unit and API tests for PayPulse AI Payment Service."""

import json
from pathlib import Path

from app.config import Settings
from app.events import PaymentEventPublisher
from app.models.payment import PaymentScenario


async def test_health_ready_and_metrics_endpoints(test_app):
    client, _ = test_app

    health_resp = await client.get("/health", headers={"X-Correlation-ID": "corr-test-101"})
    assert health_resp.status_code == 200
    assert health_resp.headers["X-Correlation-ID"] == "corr-test-101"
    health_data = health_resp.json()
    assert health_data["status"] == "healthy"
    assert health_data["service"] == "payment-service"

    ready_resp = await client.get("/ready")
    assert ready_resp.status_code == 200
    assert ready_resp.json()["status"] in ("ready", "degraded")

    metrics_resp = await client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "http_requests_total" in metrics_resp.text


async def test_all_five_scenarios_and_statistics(test_app):
    client, _ = test_app

    # 1. Normal scenario
    resp = await client.post(
        "/api/v1/simulator/scenarios/normal",
        json={"seed": 42, "immediate_batch": 30},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["active_scenario"] == "normal"
    assert data["immediate_transactions_generated"] == 30

    stats_normal = (await client.get("/api/v1/payments/statistics")).json()
    assert stats_normal["total_transactions"] == 30
    assert stats_normal["success_rate"] >= 85.0

    # 2. Failure spike scenario
    resp_spike = await client.post(
        "/api/v1/simulator/scenarios/failure_spike",
        json={"seed": 42, "immediate_batch": 40},
    )
    assert resp_spike.status_code == 200
    assert resp_spike.json()["previous_scenario"] == "normal"
    assert resp_spike.json()["active_scenario"] == "failure_spike"

    # 3. High latency, 4. Service outage, 5. Upstream failure
    for scen in ("high_latency", "service_outage", "upstream_failure"):
        r = await client.post(
            f"/api/v1/simulator/scenarios/{scen}",
            json={"seed": 77, "immediate_batch": 15},
        )
        assert r.status_code == 200
        assert r.json()["active_scenario"] == scen

    # Check payments list filtering and pagination
    failed_list = (await client.get("/api/v1/payments?status=FAILED&limit=10&offset=0")).json()
    assert failed_list["total"] > 0
    assert all(item["status"] == "FAILED" for item in failed_list["items"])

    outage_list = (await client.get("/api/v1/payments?scenario=service_outage&limit=50")).json()
    assert outage_list["total"] == 15
    assert all(item["scenario"] == "service_outage" for item in outage_list["items"])


async def test_deterministic_scenario_reproducibility(test_app):
    client, _ = test_app

    # Run failure_spike with seed 999
    await client.post(
        "/api/v1/simulator/scenarios/failure_spike",
        json={"seed": 999, "immediate_batch": 10},
    )
    first_batch = (await client.get("/api/v1/payments?scenario=failure_spike&limit=10")).json()["items"]

    # Re-run high_latency then failure_spike again with same seed 999
    await client.post(
        "/api/v1/simulator/scenarios/failure_spike",
        json={"seed": 999, "immediate_batch": 10},
    )
    all_spike = (await client.get("/api/v1/payments?scenario=failure_spike&limit=20")).json()["items"]
    second_run = all_spike[:10]
    first_run = all_spike[10:]

    # Ordered newest-first: exact same deterministic attributes must match
    assert [t["status"] for t in first_run] == [t["status"] for t in second_run]
    assert [t["latency_ms"] for t in first_run] == [t["latency_ms"] for t in second_run]
    assert [t["amount"] for t in first_run] == [t["amount"] for t in second_run]
    assert len(first_batch) == 10


async def test_simulator_start_stop_and_status(test_app):
    client, _ = test_app

    initial = (await client.get("/api/v1/simulator/status")).json()
    assert initial["running"] is False

    started = (
        await client.post(
            "/api/v1/simulator/start",
            json={"rps": 5.0, "seed": 123, "scenario": "normal"},
        )
    ).json()
    assert started["running"] is True
    assert started["rps"] == 5.0
    assert started["seed"] == 123

    stopped = (await client.post("/api/v1/simulator/stop")).json()
    assert stopped["running"] is False


async def test_invalid_scenario_returns_standard_error_envelope(test_app):
    client, _ = test_app
    resp = await client.post("/api/v1/simulator/scenarios/non_existent_scenario")
    assert resp.status_code == 422
    err = resp.json()
    assert err["error_code"] == "VALIDATION_ERROR"
    assert "correlation_id" in err
    assert "timestamp" in err


async def test_emitted_event_conforms_to_shared_contract(test_app):
    client, simulator = test_app
    txns, _ = await simulator.generate_batch(5, correlation_id="corr-contract-check")
    publisher = PaymentEventPublisher(Settings(payment_telemetry_enabled=True))

    payment_evt = publisher.build_payment_event(txns[0])
    snapshot_evt = publisher.build_batch_telemetry_snapshot(
        txns,
        PaymentScenario.NORMAL,
        "corr-contract-check",
    )

    # Verify required envelope keys from shared/events/event-envelope-v1.schema.json
    envelope_schema = json.loads(
        (Path(__file__).resolve().parents[3] / "shared/events/event-envelope-v1.schema.json").read_text()
    )
    for key in envelope_schema["required"]:
        assert key in payment_evt
        assert key in snapshot_evt

    assert payment_evt["event_type"] == "payment.transaction.completed"
    assert payment_evt["correlation_id"] == "corr-contract-check"
    assert snapshot_evt["event_type"] == "telemetry.metric.ingested"
    assert snapshot_evt["payload"]["metrics"]["transaction_volume"] == 5


async def test_deployment_and_canary_rollback_flow(test_app):
    client, _ = test_app

    init = (await client.get("/api/v1/simulator/deployments")).json()
    assert init["active_version"] == "v2.4.0"

    dep = (
        await client.post(
            "/api/v1/simulator/deploy",
            json={"version": "v2.4.1", "commit_sha": "deadbeef", "scenario": "failure_spike"},
        )
    ).json()
    assert dep["active_version"] == "v2.4.1"
    assert dep["previous_version"] == "v2.4.0"
    assert dep["deployment"]["status"] == "DEGRADED"

    rb = (await client.post("/api/v1/simulator/rollback")).json()
    assert rb["active_version"] == "v2.4.0"
    assert rb["rolled_back_from"] == "v2.4.1"
    assert rb["deployment"]["action"] == "rollback"
    assert rb["deployment"]["status"] == "HEALTHY"


async def test_db_diagnostics_and_pool_drain(test_app):
    client, _ = test_app

    await client.post("/api/v1/simulator/scenarios/failure_spike", json={"seed": 42, "immediate_batch": 10})
    diag = (await client.get("/api/v1/payments/db-diagnostics")).json()
    assert diag["status"] == "CRITICAL"
    assert diag["utilization_pct"] >= 90.0
    assert diag["waiting_requests"] > 0
    assert len(diag["slow_queries"]) >= 1

    drained = (await client.post("/api/v1/simulator/db/drain")).json()
    assert drained["status"] == "HEALTHY"
    assert drained["active_scenario"] == "normal"

    diag_after = (await client.get("/api/v1/payments/db-diagnostics")).json()
    assert diag_after["status"] == "HEALTHY"
    assert diag_after["utilization_pct"] < 50.0
