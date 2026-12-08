"""Cross-signal event correlation engine (metrics, logs, deployments, dependencies)."""

import logging
import httpx

from app.config import Settings
from app.models.ai import (
    AnomalyDetectResponse,
    CorrelatedContext,
    TelemetryObservation,
)

logger = logging.getLogger("ai-engine.correlator")

SERVICE_DEPENDENCY_GRAPH: dict[str, list[str]] = {
    "payment-service": [
        "synthetic-ledger-db",
        "synthetic-clearing-switch",
        "synthetic-fraud-scorer",
        "synthetic-core-processor",
    ],
    "telemetry-service": ["postgres", "redis"],
    "incident-service": ["payment-service", "telemetry-service", "postgres"],
}


class EventCorrelator:
    """Correlates payment failures, latency spikes, infra saturation, logs, and deployments."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def correlate(
        self,
        service_name: str,
        correlation_id: str,
        observation: TelemetryObservation,
        anomaly: AnomalyDetectResponse,
        logs: list[str] | None = None,
        error_codes: list[str] | None = None,
        deployment_recent: bool = False,
        http_client: httpx.AsyncClient | None = None,
    ) -> CorrelatedContext:
        """Gather correlated telemetry events/logs from Telemetry Service and merge evidence."""
        merged_errors: list[str] = list(error_codes or [])
        merged_logs: list[str] = list(logs or [])
        deployment_detected = deployment_recent
        correlated_count = len(merged_logs)

        # Fetch correlated events from Telemetry Service with bounded timeout
        if http_client is not None:
            try:
                url = f"{self._settings.telemetry_service_url.rstrip('/')}/api/v1/telemetry/events"
                resp = await http_client.get(
                    url,
                    params={"correlation_id": correlation_id, "limit": 25},
                    headers={self._settings.correlation_id_header: correlation_id},
                )
                if resp.status_code == 200:
                    items = resp.json().get("items", [])
                    correlated_count += len(items)
                    for item in items:
                        payload = item.get("payload", {})
                        err = payload.get("error_code")
                        if err and err not in merged_errors:
                            merged_errors.append(str(err))
                        if item.get("category") == "deployment":
                            deployment_detected = True
                        if item.get("message"):
                            merged_logs.append(str(item["message"]))
            except Exception as exc:
                logger.debug("Telemetry correlation lookup skipped (%s)", exc)

        # Infer error codes from log lines if explicit error_codes weren't passed
        known_codes = (
            "DB_POOL_EXHAUSTED",
            "TXN_LOCK_WAIT_EXCEEDED",
            "PAYMENT_GATEWAY_TIMEOUT",
            "UPSTREAM_503_UNAVAILABLE",
            "UPSTREAM_SWITCH_TIMEOUT",
            "CLEARING_PARTNER_ERROR",
            "PROCESSOR_UNAVAILABLE",
            "CIRCUIT_BREAKER_OPEN",
            "WORKER_CRASH_502",
            "DOWNSTREAM_SLOW_RESPONSE",
            "GATEWAY_READ_TIMEOUT",
        )
        joined_logs = " ".join(merged_logs).upper()
        for code in known_codes:
            if code in joined_logs and code not in merged_errors:
                merged_errors.append(code)

        # Build concise evidence signals linking metrics + infra + dependencies
        evidence_signals: list[str] = []
        for dev in anomaly.deviations:
            if dev.is_anomalous:
                evidence_signals.append(
                    f"{dev.metric} deviated to {dev.current_value} (baseline {dev.baseline_mean}, z={dev.z_score})"
                )

        if observation.db_connection_utilization >= 0.80:
            evidence_signals.append(
                f"Database connection utilization elevated at {observation.db_connection_utilization:.0%}"
            )
        if observation.cpu_utilization >= 0.80:
            evidence_signals.append(f"CPU utilization elevated at {observation.cpu_utilization:.0%}")
        if merged_errors:
            evidence_signals.append(f"Observed error codes: {', '.join(merged_errors[:5])}")
        if deployment_detected:
            evidence_signals.append("Recent deployment event correlated within active incident window")

        dependents = list(SERVICE_DEPENDENCY_GRAPH.get(service_name, []))
        # Narrow dependency highlight if error codes point to specific upstream
        if any(c.startswith("UPSTREAM_") or "CLEARING" in c for c in merged_errors):
            if "synthetic-clearing-switch" not in dependents:
                dependents.append("synthetic-clearing-switch")

        return CorrelatedContext(
            service_name=service_name,
            correlation_id=correlation_id,
            dependent_services=dependents,
            error_codes=merged_errors,
            correlated_events_count=correlated_count,
            deployment_events_detected=deployment_detected,
            evidence_signals=evidence_signals,
        )
