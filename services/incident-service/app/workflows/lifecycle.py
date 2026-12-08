"""Incident lifecycle state machine, deduplication, human approval, and simulated remediation."""

from datetime import datetime, timedelta, timezone
import logging
import time
from typing import Any
import uuid

from fastapi import HTTPException
import httpx
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.metrics import (
    ACTIVE_INCIDENTS_GAUGE,
    INCIDENT_PROCESSING_DURATION_SECONDS,
    INCIDENT_REMEDIATIONS_TOTAL,
    INCIDENTS_TOTAL,
)
from app.models.incident import (
    Incident,
    IncidentApproveRequest,
    IncidentCreateRequest,
    IncidentRemediateRequest,
    IncidentStatus,
    IncidentUpdateRequest,
)

logger = logging.getLogger("incident-service.workflow")


def _ensure_utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _timeline_entry(event: str, actor: str, details: str, correlation_id: str | None = None) -> dict[str, Any]:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "actor": actor,
        "details": details,
        "correlation_id": correlation_id,
    }


class IncidentWorkflowService:
    """Manages incident deduplication, lifecycle transitions, approvals, and simulated recovery."""

    def __init__(
        self,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._http_client: httpx.AsyncClient | None = None

    async def start(self) -> None:
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._settings.http_timeout_seconds),
            )

    async def close(self) -> None:
        if self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None

    async def _refresh_active_gauge(self, session: AsyncSession) -> None:
        active_count = int(
            (
                await session.execute(
                    select(func.count(Incident.id)).where(Incident.status != IncidentStatus.RESOLVED.value)
                )
            ).scalar_one()
            or 0
        )
        ACTIVE_INCIDENTS_GAUGE.set(active_count)

    async def create_or_deduplicate(
        self,
        session: AsyncSession,
        req: IncidentCreateRequest,
        actor: str = "ai-engine",
    ) -> tuple[Incident, bool]:
        """Create a new incident or merge into an open duplicate within the dedup window."""
        now = datetime.now(timezone.utc)
        corr_id = req.correlation_id or f"corr-{uuid.uuid4().hex[:12]}"

        if req.idempotency_key:
            cutoff = now - timedelta(seconds=self._settings.incident_dedup_window_seconds)
            existing = (
                await session.execute(
                    select(Incident)
                    .where(
                        Incident.idempotency_key == req.idempotency_key,
                        Incident.status != IncidentStatus.RESOLVED.value,
                    )
                    .order_by(desc(Incident.detected_at))
                )
            ).scalars().first()

            if existing is not None and _ensure_utc(existing.detected_at) >= cutoff:
                # Merge new evidence without creating duplicate incidents
                merged_evidence = list(existing.supporting_evidence)
                for ev in req.supporting_evidence:
                    if ev not in merged_evidence:
                        merged_evidence.append(ev)
                existing.supporting_evidence = merged_evidence
                existing.updated_at = now
                timeline = list(existing.timeline)
                timeline.append(
                    _timeline_entry(
                        "DEDUP_EVIDENCE_MERGED",
                        actor,
                        f"Merged correlated anomaly evidence (correlation_id={corr_id}).",
                        correlation_id=corr_id,
                    )
                )
                existing.timeline = timeline
                await session.commit()
                await session.refresh(existing)
                return existing, False

        incident_id = f"INC-{uuid.uuid4().hex[:8].upper()}"
        timeline = [
            _timeline_entry(
                IncidentStatus.DETECTED.value,
                actor,
                f"Incident detected: {req.title}",
                correlation_id=corr_id,
            )
        ]

        initial_status = IncidentStatus.DETECTED.value
        if req.probable_root_cause:
            timeline.append(
                _timeline_entry(
                    IncidentStatus.INVESTIGATING.value,
                    actor,
                    "AI correlation attached telemetry, dependency graph, and error evidence.",
                    correlation_id=corr_id,
                )
            )
            timeline.append(
                _timeline_entry(
                    IncidentStatus.IDENTIFIED.value,
                    actor,
                    f"Probable root cause identified: {req.probable_root_cause} (confidence={req.confidence or 'N/A'}%).",
                    correlation_id=corr_id,
                )
            )
            initial_status = IncidentStatus.IDENTIFIED.value

        incident = Incident(
            incident_id=incident_id,
            idempotency_key=req.idempotency_key,
            title=req.title,
            severity=req.severity.value,
            status=initial_status,
            affected_services=req.affected_services,
            probable_root_cause=req.probable_root_cause,
            supporting_evidence=req.supporting_evidence,
            ai_recommendations=req.ai_recommendations,
            confidence=req.confidence,
            business_impact=req.business_impact,
            simulated_remediation_action=req.simulated_remediation_action,
            ai_analysis_id=req.ai_analysis_id,
            correlation_id=corr_id,
            timeline=timeline,
            detected_at=now,
            updated_at=now,
        )
        session.add(incident)
        await session.commit()
        await session.refresh(incident)

        INCIDENTS_TOTAL.labels(severity=incident.severity).inc()
        await self._refresh_active_gauge(session)
        return incident, True

    async def get_by_id(self, session: AsyncSession, incident_id: str) -> Incident:
        incident = (
            await session.execute(select(Incident).where(Incident.incident_id == incident_id))
        ).scalar_one_or_none()
        if incident is None:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")
        return incident

    async def update_incident(
        self,
        session: AsyncSession,
        incident_id: str,
        req: IncidentUpdateRequest,
        correlation_id: str | None = None,
    ) -> Incident:
        incident = await self.get_by_id(session, incident_id)
        now = datetime.now(timezone.utc)
        timeline = list(incident.timeline)

        if req.status is not None and req.status.value != incident.status:
            incident.status = req.status.value
            if req.status == IncidentStatus.RESOLVED and incident.resolved_at is None:
                incident.resolved_at = now
            timeline.append(
                _timeline_entry(req.status.value, "sre-operator", f"Status changed to {req.status.value}.", correlation_id)
            )
        if req.severity is not None:
            incident.severity = req.severity.value
        if req.probable_root_cause is not None:
            incident.probable_root_cause = req.probable_root_cause
        if req.resolution_notes is not None:
            incident.resolution_notes = req.resolution_notes
        if req.additional_evidence:
            evidence = list(incident.supporting_evidence)
            for item in req.additional_evidence:
                if item not in evidence:
                    evidence.append(item)
            incident.supporting_evidence = evidence

        incident.timeline = timeline
        incident.updated_at = now
        await session.commit()
        await session.refresh(incident)
        await self._refresh_active_gauge(session)
        return incident

    async def approve_incident(
        self,
        session: AsyncSession,
        incident_id: str,
        req: IncidentApproveRequest,
        correlation_id: str | None = None,
    ) -> Incident:
        """Record mandatory human approval before simulated remediation."""
        incident = await self.get_by_id(session, incident_id)
        if incident.status == IncidentStatus.RESOLVED.value:
            raise HTTPException(status_code=409, detail=f"Incident {incident_id} is already resolved.")

        now = datetime.now(timezone.utc)
        incident.approved_by = req.approved_by
        incident.approval_comment = req.comment
        incident.approved_at = now
        incident.status = IncidentStatus.REMEDIATION_PENDING.value
        incident.updated_at = now

        timeline = list(incident.timeline)
        timeline.append(
            _timeline_entry(
                IncidentStatus.REMEDIATION_PENDING.value,
                req.approved_by,
                f"Human SRE approval granted for simulated remediation ({incident.simulated_remediation_action}). Comment: {req.comment}",
                correlation_id or incident.correlation_id,
            )
        )
        incident.timeline = timeline

        await session.commit()
        await session.refresh(incident)
        return incident

    async def remediate_incident(
        self,
        session: AsyncSession,
        incident_id: str,
        req: IncidentRemediateRequest,
        correlation_id: str | None = None,
    ) -> Incident:
        """Execute simulated remediation against payment-service and verify recovery."""
        started = time.perf_counter()
        incident = await self.get_by_id(session, incident_id)

        if incident.status == IncidentStatus.RESOLVED.value:
            raise HTTPException(status_code=409, detail=f"Incident {incident_id} is already resolved.")

        if self._settings.require_human_approval and not incident.approved_by:
            raise HTTPException(
                status_code=409,
                detail="Human approval is required before executing simulated remediation.",
            )

        corr = correlation_id or incident.correlation_id
        action_name = incident.simulated_remediation_action or "restore_normal_baseline"
        recovery_result = await self._execute_simulated_recovery(corr, action_name)

        now = datetime.now(timezone.utc)
        timeline = list(incident.timeline)
        timeline.append(
            _timeline_entry(
                "SIMULATED_REMEDIATION_EXECUTED",
                req.executed_by,
                f"Executed simulated action '{action_name}' against synthetic payment-service.",
                corr,
            )
        )
        timeline.append(
            _timeline_entry(
                "RECOVERY_VERIFIED" if recovery_result["verified"] else "RECOVERY_PARTIAL",
                "incident-service",
                recovery_result["summary"],
                corr,
            )
        )
        timeline.append(
            _timeline_entry(
                IncidentStatus.RESOLVED.value,
                req.executed_by,
                "Incident resolved after simulated remediation and recovery check.",
                corr,
            )
        )

        incident.status = IncidentStatus.RESOLVED.value
        incident.resolved_at = now
        incident.updated_at = now
        incident.remediation_details = recovery_result
        incident.resolution_notes = req.notes or recovery_result["summary"]
        incident.timeline = timeline

        await session.commit()
        await session.refresh(incident)
        await self._refresh_active_gauge(session)

        elapsed = time.perf_counter() - started
        INCIDENT_PROCESSING_DURATION_SECONDS.labels(operation="remediate").observe(elapsed)
        INCIDENT_REMEDIATIONS_TOTAL.labels(
            outcome="verified" if recovery_result["verified"] else "simulated_local"
        ).inc()
        return incident

    async def _execute_simulated_recovery(self, correlation_id: str, action_name: str) -> dict[str, Any]:
        """Safely switch synthetic payment-service back to `normal` and verify statistics."""
        headers = {
            self._settings.correlation_id_header: correlation_id,
            "X-Internal-Service-Token": self._settings.internal_service_token,
        }
        payment_restored = False
        post_recovery_stats: dict[str, Any] | None = None
        telemetry_status: str = "unchecked"

        if self._http_client is not None:
            restore_url = f"{self._settings.payment_service_url.rstrip('/')}/api/v1/simulator/scenarios/normal"
            for _ in range(max(1, self._settings.http_max_retries)):
                try:
                    resp = await self._http_client.post(
                        restore_url,
                        json={"seed": 42, "immediate_batch": 20},
                        headers=headers,
                    )
                    if resp.status_code < 300:
                        payment_restored = True
                        break
                except Exception as exc:
                    logger.debug("Payment restore call failed: %s", exc)

            if payment_restored:
                try:
                    stats_url = f"{self._settings.payment_service_url.rstrip('/')}/api/v1/payments/statistics"
                    s_resp = await self._http_client.get(
                        stats_url,
                        params={"window_minutes": 2},
                        headers=headers,
                    )
                    if s_resp.status_code == 200:
                        post_recovery_stats = s_resp.json()
                except Exception as exc:
                    logger.debug("Post-recovery stats check failed: %s", exc)

                try:
                    tel_url = f"{self._settings.telemetry_service_url.rstrip('/')}/api/v1/telemetry/services"
                    t_resp = await self._http_client.get(tel_url, headers=headers)
                    if t_resp.status_code == 200:
                        services = t_resp.json().get("services", [])
                        for svc in services:
                            if svc.get("service_name") == "payment-service":
                                telemetry_status = str(svc.get("status", "UNKNOWN"))
                except Exception:
                    telemetry_status = "unreachable"

        verified = bool(
            payment_restored
            and post_recovery_stats is not None
            and post_recovery_stats.get("active_scenario") == "normal"
        )
        if verified:
            summary = (
                f"Simulated action '{action_name}' restored payment-service to normal scenario "
                f"(recent success_rate={post_recovery_stats.get('success_rate')}%, "
                f"avg_latency={post_recovery_stats.get('avg_latency_ms')}ms, telemetry={telemetry_status})."
            )
        elif payment_restored:
            summary = f"Simulated action '{action_name}' switched payment-service back to normal scenario."
        else:
            summary = (
                f"Simulated action '{action_name}' recorded in dry-run mode "
                "(payment-service unreachable during standalone check)."
            )

        return {
            "action": action_name,
            "payment_service_restored": payment_restored,
            "verified": verified,
            "telemetry_status": telemetry_status,
            "post_recovery_statistics": post_recovery_stats,
            "summary": summary,
            "executed_at": datetime.now(timezone.utc).isoformat(),
        }
