"""Full AI analysis pipeline, Redis Streams integration, and Incident Service trigger."""

import asyncio
from datetime import datetime, timezone
import json
import logging
import socket
import time
from typing import Any
import uuid

import httpx
import redis.asyncio as aioredis
from redis.exceptions import ResponseError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.anomaly_detection.detector import AnomalyDetector
from app.config import Settings
from app.event_correlation.correlator import EventCorrelator
from app.llm.provider import LLMProviderClient
from app.metrics import AI_ANALYSIS_DURATION_SECONDS, AI_ANOMALIES_DETECTED_TOTAL
from app.models.ai import (
    AIInsight,
    AnalyzeRequest,
    AnalyzeResponse,
    TelemetryObservation,
)
from app.recommendations.engine import RecommendationEngine
from app.root_cause_analysis.engine import DeterministicRCAEngine

logger = logging.getLogger("ai-engine.pipeline")


class AIPipelineCoordinator:
    """Coordinates anomaly detection, correlation, RCA, LLM/fallback, and Incident creation."""

    def __init__(
        self,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self.detector = AnomalyDetector(
            contamination=settings.anomaly_contamination,
            zscore_threshold=settings.zscore_threshold,
        )
        self.correlator = EventCorrelator(settings)
        self.recommender = RecommendationEngine()
        self.rca_engine = DeterministicRCAEngine(self.recommender)
        self.llm = LLMProviderClient(settings)

        self._http_client: httpx.AsyncClient | None = None
        self._redis: aioredis.Redis | None = None
        self._running = False
        self._consumer_task: asyncio.Task | None = None
        self._consumer_name = f"ai-{socket.gethostname()}"

    async def start(self) -> None:
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._settings.http_timeout_seconds),
            )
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
                logger.warning("Redis unavailable in AI Engine (%s); continuing.", exc)
                self._redis = None

        if self._settings.enable_stream_consumer and not self._running:
            self._running = True
            self._consumer_task = asyncio.create_task(self._consume_telemetry_stream())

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
        if self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None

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

    async def _fetch_telemetry_baseline(self, service_name: str) -> list[TelemetryObservation]:
        if self._http_client is None:
            return []
        try:
            url = f"{self._settings.telemetry_service_url.rstrip('/')}/api/v1/telemetry/metrics"
            resp = await self._http_client.get(url, params={"service": service_name, "limit": 50})
            if resp.status_code != 200:
                return []
            items = resp.json().get("items", [])
            # Filter out critical degradation samples so baseline stays representative
            normals = [
                TelemetryObservation(
                    failure_rate=float(item.get("failure_rate", 0.01)),
                    transaction_volume=int(item.get("transaction_volume", 20)),
                    avg_latency_ms=float(item.get("avg_latency_ms", 55.0)),
                    p95_latency_ms=float(item.get("p95_latency_ms", 110.0)),
                    timeout_rate=float(item.get("timeout_rate", 0.002)),
                    error_rate=float(item.get("error_rate", 0.01)),
                    availability=float(item.get("availability", 1.0)),
                    db_connection_utilization=float(item.get("db_connection_utilization", 0.32)),
                    cpu_utilization=float(item.get("cpu_utilization", 0.28)),
                    memory_utilization=float(item.get("memory_utilization", 0.40)),
                )
                for item in items
                if float(item.get("failure_rate", 0.0)) < 0.05 and float(item.get("availability", 1.0)) >= 0.95
            ]
            return normals
        except Exception:
            return []

    async def run_full_analysis(self, req: AnalyzeRequest) -> AnalyzeResponse:
        """Execute anomaly detection, correlation, RCA (LLM + fallback), persist insight, and trigger incident."""
        started = time.perf_counter()
        corr_id = req.correlation_id or f"corr-{uuid.uuid4().hex[:12]}"
        analysis_id = f"AI-{uuid.uuid4().hex[:10].upper()}"

        baseline = req.baseline_observations
        if len(baseline) < 10:
            fetched = await self._fetch_telemetry_baseline(req.service_name)
            if len(fetched) >= 10:
                baseline = fetched

        anomaly = self.detector.detect(
            service_name=req.service_name,
            current=req.current_observation,
            baseline=baseline,
        )

        correlation = await self.correlator.correlate(
            service_name=req.service_name,
            correlation_id=corr_id,
            observation=req.current_observation,
            anomaly=anomaly,
            logs=req.logs,
            error_codes=req.error_codes,
            deployment_recent=req.deployment_recent,
            http_client=self._http_client,
        )

        det_rca, cause_key, sim_action = self.rca_engine.analyze(
            service_name=req.service_name,
            observation=req.current_observation,
            anomaly=anomaly,
            correlation=correlation,
        )

        analysis_mode = "statistical_deterministic_fallback"
        final_rca = det_rca

        if anomaly.anomaly_detected and self.llm.is_enabled:
            llm_rca = await self.llm.generate_validated_rca(
                service_name=req.service_name,
                observation=req.current_observation,
                anomaly=anomaly,
                correlation=correlation,
                runbook_actions=det_rca.recommended_actions,
                http_client=self._http_client,
            )
            if llm_rca is not None:
                final_rca = llm_rca
                analysis_mode = "llm_augmented"

        created_at = datetime.now(timezone.utc)
        insight = AIInsight(
            analysis_id=analysis_id,
            service_name=req.service_name,
            correlation_id=corr_id,
            anomaly_detected=anomaly.anomaly_detected,
            anomaly_score=anomaly.anomaly_score,
            severity=final_rca.severity,
            analysis_mode=analysis_mode,
            probable_root_cause=final_rca.probable_root_cause,
            confidence=final_rca.confidence,
            rca_output=final_rca.model_dump(),
            anomaly_details=anomaly.model_dump(mode="json"),
            created_at=created_at,
        )

        async with self._session_factory() as session:
            session.add(insight)
            await session.commit()

        elapsed = time.perf_counter() - started
        AI_ANALYSIS_DURATION_SECONDS.labels(analysis_mode=analysis_mode).observe(elapsed)
        if anomaly.anomaly_detected:
            AI_ANOMALIES_DETECTED_TOTAL.labels(
                service_name=req.service_name,
                severity=final_rca.severity,
            ).inc()

        await self._emit_ai_event(
            analysis_id=analysis_id,
            corr_id=corr_id,
            anomaly_detected=anomaly.anomaly_detected,
            anomaly_score=anomaly.anomaly_score,
            analysis_mode=analysis_mode,
            rca=final_rca.model_dump(),
        )

        incident_created = False
        if anomaly.anomaly_detected and final_rca.severity in ("MEDIUM", "HIGH", "CRITICAL"):
            incident_created = await self._notify_incident_service(
                analysis_id=analysis_id,
                service_name=req.service_name,
                corr_id=corr_id,
                cause_key=cause_key,
                sim_action=sim_action,
                rca=final_rca.model_dump(),
            )

        return AnalyzeResponse(
            analysis_id=analysis_id,
            service_name=req.service_name,
            correlation_id=corr_id,
            anomaly=anomaly,
            correlation=correlation,
            rca=final_rca,
            analysis_mode=analysis_mode,
            simulated_remediation_action=sim_action,
            incident_created=incident_created,
            created_at=created_at,
        )

    async def _emit_ai_event(
        self,
        analysis_id: str,
        corr_id: str,
        anomaly_detected: bool,
        anomaly_score: float,
        analysis_mode: str,
        rca: dict[str, Any],
    ) -> None:
        if self._redis is None:
            return
        envelope = {
            "event_id": str(uuid.uuid4()),
            "event_type": "ai.rca.completed" if anomaly_detected else "ai.anomaly.evaluated",
            "schema_version": "1.0.0",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source_service": self._settings.service_name,
            "correlation_id": corr_id,
            "idempotency_key": f"ai-{analysis_id}",
            "payload": {
                "analysis_id": analysis_id,
                "anomaly_detected": anomaly_detected,
                "anomaly_score": anomaly_score,
                "severity": rca["severity"],
                "affected_services": rca["affected_services"],
                "analysis_mode": analysis_mode,
                "rca": rca,
            },
        }
        try:
            await self._redis.xadd(
                self._settings.ai_stream_key,
                {"event": json.dumps(envelope)},
                maxlen=5000,
                approximate=True,
            )
        except Exception as exc:
            logger.debug("Redis AI stream publish failed: %s", exc)

    async def _notify_incident_service(
        self,
        analysis_id: str,
        service_name: str,
        corr_id: str,
        cause_key: str,
        sim_action: str,
        rca: dict[str, Any],
    ) -> bool:
        if not self._settings.incident_trigger_enabled or self._http_client is None:
            return False
        url = f"{self._settings.incident_service_url.rstrip('/')}/api/v1/incidents"
        headers = {
            self._settings.correlation_id_header: corr_id,
            "X-Internal-Service-Token": self._settings.internal_service_token,
        }
        body = {
            "title": f"{rca['severity']}: {rca['probable_root_cause']} on {service_name}",
            "severity": rca["severity"],
            "affected_services": rca["affected_services"],
            "probable_root_cause": rca["probable_root_cause"],
            "supporting_evidence": rca["supporting_evidence"],
            "ai_recommendations": rca["recommended_actions"],
            "confidence": rca["confidence"],
            "business_impact": rca["business_impact"],
            "simulated_remediation_action": sim_action,
            "correlation_id": corr_id,
            "idempotency_key": f"{service_name}:{cause_key}",
            "ai_analysis_id": analysis_id,
        }
        for _ in range(max(1, self._settings.http_max_retries)):
            try:
                resp = await self._http_client.post(url, json=body, headers=headers)
                if resp.status_code < 300:
                    return True
            except Exception as exc:
                logger.debug("Incident Service trigger skipped/failed: %s", exc)
        return False

    async def _consume_telemetry_stream(self) -> None:
        while self._running:
            try:
                if self._redis is None:
                    await asyncio.sleep(3.0)
                    continue
                try:
                    await self._redis.xgroup_create(
                        name=self._settings.telemetry_stream_key,
                        groupname="ai-engine-group",
                        id="0",
                        mkstream=True,
                    )
                except ResponseError as exc:
                    if "BUSYGROUP" not in str(exc):
                        raise

                records = await self._redis.xreadgroup(
                    groupname="ai-engine-group",
                    consumername=self._consumer_name,
                    streams={self._settings.telemetry_stream_key: ">"},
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
                                metrics = payload.get("metrics", {})
                                if metrics:
                                    obs = TelemetryObservation(
                                        failure_rate=float(metrics.get("failure_rate", 0.0)),
                                        transaction_volume=int(metrics.get("transaction_volume", 0)),
                                        avg_latency_ms=float(metrics.get("avg_latency_ms", 0.0)),
                                        p95_latency_ms=float(metrics.get("p95_latency_ms", 0.0)),
                                        timeout_rate=float(metrics.get("timeout_rate", 0.0)),
                                        error_rate=float(metrics.get("error_rate", 0.0)),
                                        availability=float(metrics.get("availability", 1.0)),
                                        db_connection_utilization=float(metrics.get("db_connection_utilization", 0.3)),
                                        cpu_utilization=float(metrics.get("cpu_utilization", 0.3)),
                                        memory_utilization=float(metrics.get("memory_utilization", 0.4)),
                                    )
                                    await self.run_full_analysis(
                                        AnalyzeRequest(
                                            service_name=str(payload.get("service_name", "payment-service")),
                                            correlation_id=evt.get("correlation_id"),
                                            current_observation=obs,
                                        )
                                    )
                            except Exception as exc:
                                logger.warning("Stream AI analysis failed for %s: %s", entry_id, exc)
                        await self._redis.xack(
                            self._settings.telemetry_stream_key,
                            "ai-engine-group",
                            entry_id,
                        )
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.debug("AI stream consumer retry: %s", exc)
                await asyncio.sleep(3.0)
