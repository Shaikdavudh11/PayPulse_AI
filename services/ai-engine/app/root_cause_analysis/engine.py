"""Deterministic evidence-grounded Root Cause Analysis (RCA) engine."""

from app.models.ai import (
    AIRCAOutput,
    AnomalyDetectResponse,
    CorrelatedContext,
    TelemetryObservation,
)
from app.recommendations.engine import RecommendationEngine


class DeterministicRCAEngine:
    """Evaluates competing root-cause hypotheses against telemetry and log evidence."""

    def __init__(self, recommender: RecommendationEngine) -> None:
        self._recommender = recommender

    def analyze(
        self,
        service_name: str,
        observation: TelemetryObservation,
        anomaly: AnomalyDetectResponse,
        correlation: CorrelatedContext,
    ) -> tuple[AIRCAOutput, str, str]:
        """Return (AIRCAOutput, matched_cause_key, simulated_remediation_action)."""
        if not anomaly.anomaly_detected:
            rec = self._recommender.recommend("Baseline healthy operations", service_name, observation)
            return (
                AIRCAOutput(
                    incident_summary=f"No anomalous behavior detected on {service_name}; metrics remain within baseline.",
                    probable_root_cause="Normal baseline operation (no active fault)",
                    supporting_evidence=[
                        f"Success rate {(1.0 - observation.failure_rate) * 100:.1f}% and P95 latency {observation.p95_latency_ms:.1f}ms match historical baseline.",
                        f"Anomaly score {anomaly.anomaly_score:.2f} below alerting threshold.",
                    ],
                    alternative_causes=[],
                    confidence=92.0,
                    severity="LOW",
                    affected_services=[service_name],
                    recommended_actions=["Continue standard automated monitoring; no remediation required."],
                    business_impact="None — synthetic payment processing operating normally.",
                ),
                "normal",
                "none",
            )

        codes = set(c.upper() for c in correlation.error_codes)

        # Score candidate hypotheses transparently from available evidence
        scores: dict[str, float] = {
            "database_saturation": 0.0,
            "service_outage": 0.0,
            "upstream_dependency_failure": 0.0,
            "api_latency": 0.0,
            "payment_timeout": 0.0,
        }

        if observation.db_connection_utilization >= 0.80:
            scores["database_saturation"] += 45.0
        if observation.avg_latency_ms >= 250.0 and observation.failure_rate >= 0.05:
            scores["database_saturation"] += 15.0
        if "DB_POOL_EXHAUSTED" in codes or "TXN_LOCK_WAIT_EXCEEDED" in codes:
            scores["database_saturation"] += 30.0
        if observation.timeout_rate >= 0.04 and observation.db_connection_utilization >= 0.80:
            scores["database_saturation"] += 10.0

        if observation.availability < 0.70:
            scores["service_outage"] += 45.0
        if observation.failure_rate >= 0.45:
            scores["service_outage"] += 30.0
        if observation.cpu_utilization >= 0.85 or observation.memory_utilization >= 0.85:
            scores["service_outage"] += 15.0
        if codes & {"PROCESSOR_UNAVAILABLE", "CIRCUIT_BREAKER_OPEN", "WORKER_CRASH_502"}:
            scores["service_outage"] += 25.0

        if codes & {"UPSTREAM_503_UNAVAILABLE", "UPSTREAM_SWITCH_TIMEOUT", "CLEARING_PARTNER_ERROR"}:
            scores["upstream_dependency_failure"] += 55.0
        if observation.failure_rate >= 0.15 and observation.db_connection_utilization < 0.65 and observation.availability >= 0.65:
            scores["upstream_dependency_failure"] += 25.0

        if observation.p95_latency_ms >= 500.0:
            scores["api_latency"] += 35.0
        if observation.avg_latency_ms >= 350.0 and observation.failure_rate < 0.15:
            scores["api_latency"] += 25.0
        if codes & {"DOWNSTREAM_SLOW_RESPONSE", "GATEWAY_READ_TIMEOUT"}:
            scores["api_latency"] += 25.0

        if observation.timeout_rate >= 0.04:
            scores["payment_timeout"] += 30.0
        if codes & {"PAYMENT_GATEWAY_TIMEOUT", "GATEWAY_READ_TIMEOUT"}:
            scores["payment_timeout"] += 25.0

        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        top_key, top_score = ranked[0]

        cause_descriptions = {
            "database_saturation": "Database connection saturation",
            "service_outage": "Payment processor service outage",
            "upstream_dependency_failure": "Upstream payment clearing dependency failure",
            "api_latency": "Downstream API latency & retry amplification",
            "payment_timeout": "Payment gateway timeout spike",
        }

        # Guard against claiming certainty without sufficient evidence
        evidence_list = list(correlation.evidence_signals)
        if not evidence_list:
            evidence_list.append(
                f"Statistical anomaly score {anomaly.anomaly_score:.2f} (max z={anomaly.max_z_score}) on {service_name}."
            )

        if top_score < 35.0:
            probable_cause = "Unclassified telemetry anomaly (insufficient diagnostic evidence)"
            confidence = round(min(48.0, 25.0 + top_score * 0.6), 1)
            alt_causes = [
                f"{cause_descriptions[k]} (partial signal match)"
                for k, s in ranked[:3]
                if s > 0
            ] or ["Transient synthetic traffic burst", "Unindexed downstream dependency slowdown"]
            rec = self._recommender.recommend(probable_cause, service_name, observation, correlation.error_codes)
        else:
            probable_cause = cause_descriptions[top_key]
            # Calibrate confidence to evidence breadth (capped at 96)
            evidence_bonus = min(12.0, len(evidence_list) * 2.5)
            confidence = round(min(96.0, max(45.0, top_score * 0.85 + evidence_bonus)), 1)
            alt_causes = [
                cause_descriptions[k]
                for k, s in ranked[1:4]
                if s >= 20.0
            ]
            if correlation.deployment_events_detected and "Recent deployment regression" not in alt_causes:
                alt_causes.append("Recent deployment regression")
            rec = self._recommender.recommend(
                probable_cause,
                service_name,
                observation,
                correlation.error_codes,
                cause_key_override=top_key,
            )

        affected = [service_name]
        if top_key == "database_saturation":
            affected.append("synthetic-ledger-db")
        elif top_key == "upstream_dependency_failure":
            affected.append("synthetic-clearing-switch")
        elif top_key == "service_outage":
            affected.append("synthetic-core-processor")
        elif top_key == "api_latency":
            affected.append("synthetic-fraud-scorer")

        success_pct = (1.0 - observation.failure_rate) * 100.0
        summary = (
            f"{service_name} reliability degraded: success rate {success_pct:.1f}%, "
            f"P95 latency {observation.p95_latency_ms:.0f}ms, "
            f"DB utilization {observation.db_connection_utilization:.0%}."
        )
        impact = (
            f"Estimated {observation.failure_rate * 100:.1f}% of synthetic payment transactions failing or timing out "
            f"(availability {observation.availability * 100:.1f}%)."
        )

        return (
            AIRCAOutput(
                incident_summary=summary,
                probable_root_cause=probable_cause,
                supporting_evidence=evidence_list,
                alternative_causes=alt_causes,
                confidence=confidence,
                severity=anomaly.severity,
                affected_services=affected,
                recommended_actions=rec.recommended_actions,
                business_impact=impact,
            ),
            top_key if top_score >= 35.0 else "general",
            rec.simulated_remediation_action,
        )
