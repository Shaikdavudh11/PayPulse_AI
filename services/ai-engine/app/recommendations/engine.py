"""Runbook-backed context-aware recovery recommendation engine."""

import json
from pathlib import Path
from typing import Any

from app.models.ai import RecommendationsResponse, TelemetryObservation

RUNBOOKS_DIR = Path(__file__).resolve().parents[2] / "runbooks"


class RecommendationEngine:
    """Loads SRE runbooks and matches recovery actions to diagnosed root causes."""

    def __init__(self, runbooks_dir: Path = RUNBOOKS_DIR) -> None:
        self._runbooks: dict[str, dict[str, Any]] = {}
        self._load_runbooks(runbooks_dir)

    def _load_runbooks(self, runbooks_dir: Path) -> None:
        if not runbooks_dir.exists():
            return
        for path in sorted(runbooks_dir.glob("*.json")):
            with path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
                cause_key = data.get("cause_key")
                if cause_key:
                    self._runbooks[cause_key] = data

    def list_runbooks(self) -> list[dict[str, Any]]:
        return list(self._runbooks.values())

    def infer_cause_key(
        self,
        probable_root_cause: str,
        observation: TelemetryObservation | None = None,
        error_codes: list[str] | None = None,
    ) -> str:
        text = probable_root_cause.lower()
        codes = {c.upper() for c in (error_codes or [])}

        if "database" in text or "connection" in text or "db" in text or "DB_POOL_EXHAUSTED" in codes:
            return "database_saturation"
        if "outage" in text or "crash" in text or "PROCESSOR_UNAVAILABLE" in codes:
            return "service_outage"
        if "upstream" in text or "clearing" in text or any(c.startswith("UPSTREAM_") for c in codes):
            return "upstream_dependency_failure"
        if "timeout" in text or (observation and observation.timeout_rate >= 0.06):
            return "payment_timeout"
        if "latency" in text or (observation and observation.p95_latency_ms >= 500):
            return "api_latency"
        return "api_latency"

    def recommend(
        self,
        probable_root_cause: str,
        service_name: str = "payment-service",
        observation: TelemetryObservation | None = None,
        error_codes: list[str] | None = None,
        cause_key_override: str | None = None,
    ) -> RecommendationsResponse:
        cause_key = cause_key_override or self.infer_cause_key(
            probable_root_cause=probable_root_cause,
            observation=observation,
            error_codes=error_codes,
        )
        rb = self._runbooks.get(cause_key)
        if rb is None:
            return RecommendationsResponse(
                runbook_id="RB-GEN-000",
                runbook_title="General Service Reliability Triage",
                cause_key="general",
                recommended_actions=[
                    f"Inspect recent logs and metrics for {service_name}.",
                    "Verify recent deployments and configuration changes.",
                    "Escalate to on-call SRE if error rates remain elevated.",
                ],
                simulated_remediation_action="restore_normal_baseline",
            )

        actions = list(rb.get("recommended_actions", []))
        if observation is not None and observation.db_connection_utilization >= 0.85 and cause_key != "database_saturation":
            actions.append(
                f"Also inspect database pool utilization ({observation.db_connection_utilization:.0%}) on {service_name}."
            )

        return RecommendationsResponse(
            runbook_id=str(rb["runbook_id"]),
            runbook_title=str(rb["title"]),
            cause_key=cause_key,
            recommended_actions=actions,
            simulated_remediation_action=str(
                rb.get("simulated_remediation_action", "restore_normal_baseline")
            ),
        )
