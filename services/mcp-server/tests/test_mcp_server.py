"""Unit tests for PayPulse AI MCP Server tools and runbook resources."""

from app import server


def test_runbooks_resource_loads_all_five_runbooks():
    runbooks = server.load_runbooks_catalog()
    assert len(runbooks) == 5
    ids = {rb["runbook_id"] for rb in runbooks}
    assert "RB-DB-001" in ids
    assert "RB-UPS-005" in ids


async def test_mcp_tools_route_through_gateway_only(monkeypatch):
    calls: list[tuple[str, str]] = []

    async def fake_request(method, path, json_body=None, params=None):
        calls.append((method, path))
        return {"ok": True, "status_code": 200, "data": {"mocked": True}}

    monkeypatch.setattr(server, "_gateway_request", fake_request)

    assert (await server.get_payment_statistics())["ok"] is True
    assert (await server.get_slo_status())["ok"] is True
    assert (await server.get_db_diagnostics())["ok"] is True
    assert (await server.get_deployments())["ok"] is True
    assert (await server.get_infrastructure_health())["ok"] is True
    assert (await server.get_ai_anomalies_and_rca())["ok"] is True
    assert (await server.list_incidents())["ok"] is True
    assert (await server.run_synthetic_scenario("failure_spike"))["ok"] is True
    assert (await server.approve_incident("INC-123", "sre-alice"))["ok"] is True
    assert (await server.remediate_incident("INC-123", "sre-alice"))["ok"] is True

    assert all(path.startswith("/api/") for _, path in calls)
    assert len(calls) == 10
