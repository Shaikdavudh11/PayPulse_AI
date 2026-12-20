"""PayPulse AI Model Context Protocol (MCP) Server.

Exposes PayPulse AI's Nginx API Gateway capabilities as typed MCP tools and
resources so AI assistants (Antigravity, Claude Desktop, Cursor, Gemini CLI)
can investigate payment anomalies, inspect SLO/DB health, and run
human-approved simulated remediations safely.
"""

import json
import os
from pathlib import Path
from typing import Any

import httpx

GATEWAY_URL = os.environ.get("PAYPULSE_GATEWAY_URL", "http://localhost:8080").rstrip("/")
RUNBOOKS_DIR = Path(__file__).resolve().parents[2] / "ai-engine" / "runbooks"


async def _gateway_request(
    method: str,
    path: str,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Send a strictly gateway-scoped HTTP request with explicit timeout."""
    url = f"{GATEWAY_URL}{path}"
    headers = {"X-Correlation-ID": "mcp-agent-call"}
    async with httpx.AsyncClient(timeout=httpx.Timeout(10.0), trust_env=False) as client:
        resp = await client.request(method, url, json=json_body, params=params, headers=headers)
        try:
            data = resp.json()
        except ValueError:
            data = {"raw": resp.text}
        if resp.status_code >= 400:
            return {"ok": False, "status_code": resp.status_code, "error": data}
        return {"ok": True, "status_code": resp.status_code, "data": data}


def load_runbooks_catalog() -> list[dict[str, Any]]:
    """Read SRE runbooks exposed as an MCP resource."""
    items: list[dict[str, Any]] = []
    if RUNBOOKS_DIR.exists():
        for path in sorted(RUNBOOKS_DIR.glob("*.json")):
            with path.open("r", encoding="utf-8") as fh:
                items.append(json.load(fh))
    return items


# ---- Tool implementations (directly testable & registered on FastMCP) ----

async def get_payment_statistics() -> dict[str, Any]:
    return await _gateway_request("GET", "/api/payments/statistics")


async def get_slo_status(
    service: str = "payment-service",
    availability_target: float = 99.5,
    p95_latency_target_ms: float = 250.0,
) -> dict[str, Any]:
    return await _gateway_request(
        "GET",
        "/api/telemetry/slo",
        params={
            "service": service,
            "availability_target": availability_target,
            "p95_latency_target_ms": p95_latency_target_ms,
        },
    )


async def get_db_diagnostics() -> dict[str, Any]:
    return await _gateway_request("GET", "/api/payments/db-diagnostics")


async def get_deployments() -> dict[str, Any]:
    return await _gateway_request("GET", "/api/payments/simulator/deployments")


async def get_infrastructure_health() -> dict[str, Any]:
    return await _gateway_request("GET", "/api/telemetry/services")


async def get_ai_anomalies_and_rca(anomaly_only: bool = True, limit: int = 10) -> dict[str, Any]:
    return await _gateway_request(
        "GET",
        "/api/ai/insights",
        params={"anomaly_only": str(anomaly_only).lower(), "limit": limit},
    )


async def list_incidents(limit: int = 20) -> dict[str, Any]:
    return await _gateway_request("GET", "/api/incidents", params={"limit": limit})


async def get_incident_report(incident_id: str) -> dict[str, Any]:
    return await _gateway_request("GET", f"/api/incidents/{incident_id}/report")


async def run_synthetic_scenario(scenario: str = "failure_spike", immediate_batch: int = 25) -> dict[str, Any]:
    return await _gateway_request(
        "POST",
        f"/api/payments/simulator/scenarios/{scenario}",
        json_body={"seed": 42, "immediate_batch": immediate_batch},
    )


async def simulate_bad_deployment(
    version: str = "v2.4.1",
    commit_sha: str = "f9e8d7c",
    scenario: str = "failure_spike",
) -> dict[str, Any]:
    return await _gateway_request(
        "POST",
        "/api/payments/simulator/deploy",
        json_body={"version": version, "commit_sha": commit_sha, "scenario": scenario},
    )


async def rollback_deployment() -> dict[str, Any]:
    return await _gateway_request("POST", "/api/payments/simulator/rollback")


async def drain_db_pool() -> dict[str, Any]:
    return await _gateway_request("POST", "/api/payments/simulator/db/drain")


async def approve_incident(incident_id: str, approved_by: str, comment: str = "Approved via MCP") -> dict[str, Any]:
    return await _gateway_request(
        "POST",
        f"/api/incidents/{incident_id}/approve",
        json_body={"approved_by": approved_by, "comment": comment},
    )


async def remediate_incident(incident_id: str, executed_by: str = "mcp-agent") -> dict[str, Any]:
    return await _gateway_request(
        "POST",
        f"/api/incidents/{incident_id}/remediate",
        json_body={"executed_by": executed_by},
    )


def build_mcp_server():
    """Instantiate FastMCP server with all PayPulse AI tools and runbook resources."""
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("paypulse-ai")
    for fn in (
        get_payment_statistics,
        get_slo_status,
        get_db_diagnostics,
        get_deployments,
        get_infrastructure_health,
        get_ai_anomalies_and_rca,
        list_incidents,
        get_incident_report,
        run_synthetic_scenario,
        simulate_bad_deployment,
        rollback_deployment,
        drain_db_pool,
        approve_incident,
        remediate_incident,
    ):
        mcp.tool()(fn)

    @mcp.resource("paypulse://runbooks")
    def runbooks_resource() -> str:
        return json.dumps(load_runbooks_catalog(), indent=2)

    return mcp


if __name__ == "__main__":
    build_mcp_server().run()
