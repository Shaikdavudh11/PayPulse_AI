"""Redis Streams publisher and consumer for Incident Service."""

import asyncio
from datetime import datetime, timezone
import json
import logging
import socket
import uuid

import redis.asyncio as aioredis
from redis.exceptions import ResponseError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.models.incident import Incident, IncidentCreateRequest, IncidentSeverity
from app.workflows.lifecycle import IncidentWorkflowService

logger = logging.getLogger("incident-service.events")


class IncidentEventCoordinator:
    """Publishes incident lifecycle events and optionally consumes AI RCA stream events."""

    def __init__(
        self,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
        workflow: IncidentWorkflowService,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._workflow = workflow
        self._redis: aioredis.Redis | None = None
        self._running = False
        self._consumer_task: asyncio.Task | None = None
        self._consumer_name = f"inc-{socket.gethostname()}"

    async def start(self) -> None:
        if self._redis is None:
            try:
                client = aioredis.from_url(
                    self._settings.redis_url,
                    encoding="utf-8",
                    decode_responses=True,
                    socket_connect_timeout=1.5,
                    socket_timeout=5.0,
                )
                await client.ping()
                self._redis = client
            except Exception as exc:
                logger.warning("Redis unavailable in Incident Service (%s); continuing.", exc)
                self._redis = None

        if self._settings.enable_stream_consumer and not self._running:
            self._running = True
            self._consumer_task = asyncio.create_task(self._consume_ai_stream())

    async def close(self) -> None:
        self._running = False
        if self._consumer_task is not None:
            self._consumer_task.cancel()
            try:
                await self._consumer_task
            except asyncio.CancelledError:
                pass
            self._consumer_task = None
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    async def check_redis_health(self) -> bool:
        if self._redis is None:
            try:
                client = aioredis.from_url(
                    self._settings.redis_url,
                    encoding="utf-8",
                    decode_responses=True,
                    socket_connect_timeout=1.0,
                    socket_timeout=1.0,
                )
                await client.ping()
                self._redis = client
                return True
            except Exception:
                return False
        try:
            await self._redis.ping()
            return True
        except Exception:
            return False

    async def publish_lifecycle_event(self, incident: Incident) -> None:
        if self._redis is None:
            return
        envelope = {
            "event_id": str(uuid.uuid4()),
            "event_type": "incident.lifecycle.updated",
            "schema_version": "1.0.0",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source_service": self._settings.service_name,
            "correlation_id": incident.correlation_id,
            "idempotency_key": f"inc-{incident.incident_id}-{incident.status}",
            "payload": {
                "incident_id": incident.incident_id,
                "title": incident.title,
                "severity": incident.severity,
                "status": incident.status,
                "affected_services": incident.affected_services,
                "probable_root_cause": incident.probable_root_cause,
                "confidence": incident.confidence,
            },
        }
        try:
            await self._redis.xadd(
                self._settings.incident_stream_key,
                {"event": json.dumps(envelope)},
                maxlen=5000,
                approximate=True,
            )
        except Exception as exc:
            logger.debug("Redis incident stream publish failed: %s", exc)

    async def _consume_ai_stream(self) -> None:
        while self._running:
            try:
                if self._redis is None:
                    await asyncio.sleep(3.0)
                    continue
                try:
                    await self._redis.xgroup_create(
                        name=self._settings.ai_stream_key,
                        groupname="incident-service-group",
                        id="0",
                        mkstream=True,
                    )
                except ResponseError as exc:
                    if "BUSYGROUP" not in str(exc):
                        raise

                records = await self._redis.xreadgroup(
                    groupname="incident-service-group",
                    consumername=self._consumer_name,
                    streams={self._settings.ai_stream_key: ">"},
                    count=10,
                    block=1000,
                )
                if not records:
                    continue
                for _stream, entries in records:
                    for entry_id, fields in entries:
                        raw = fields.get("event")
                        if raw:
                            try:
                                evt = json.loads(raw)
                                payload = evt.get("payload", {})
                                rca = payload.get("rca", {})
                                if payload.get("anomaly_detected") and rca.get("severity") in (
                                    "MEDIUM",
                                    "HIGH",
                                    "CRITICAL",
                                ):
                                    affected = rca.get("affected_services") or ["payment-service"]
                                    req = IncidentCreateRequest(
                                        title=f"{rca['severity']}: {rca['probable_root_cause']} on {affected[0]}",
                                        severity=IncidentSeverity(rca["severity"]),
                                        affected_services=affected,
                                        probable_root_cause=rca.get("probable_root_cause"),
                                        supporting_evidence=rca.get("supporting_evidence", []),
                                        ai_recommendations=rca.get("recommended_actions", []),
                                        confidence=rca.get("confidence"),
                                        business_impact=rca.get("business_impact"),
                                        correlation_id=evt.get("correlation_id"),
                                        idempotency_key=f"{affected[0]}:{rca.get('probable_root_cause', 'anomaly')}",
                                        ai_analysis_id=payload.get("analysis_id"),
                                    )
                                    async with self._session_factory() as session:
                                        inc, _ = await self._workflow.create_or_deduplicate(session, req)
                                    await self.publish_lifecycle_event(inc)
                            except Exception as exc:
                                logger.warning("Failed handling AI stream entry %s: %s", entry_id, exc)
                        await self._redis.xack(
                            self._settings.ai_stream_key,
                            "incident-service-group",
                            entry_id,
                        )
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.debug("AI stream consumer retry: %s", exc)
                await asyncio.sleep(3.0)
