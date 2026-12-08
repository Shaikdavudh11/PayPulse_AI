"""Telemetry normalization, PII scrubbing, aggregation, and AI forwarding."""

from datetime import datetime, timedelta, timezone
import json
import logging
from typing import Any
import uuid

import httpx
import redis.asyncio as aioredis
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.metrics import (
    TELEMETRY_EVENTS_INGESTED_TOTAL,
    TELEMETRY_METRICS_INGESTED_TOTAL,
    TELEMETRY_SERVICE_AVAILABILITY,
)
from app.models.telemetry import (
    ServiceHealthItem,
    TelemetryCategory,
    TelemetryEvent,
    TelemetryMetric,
    TelemetrySeverity,
)

logger = logging.getLogger("telemetry-service.processor")

BLOCKED_PII_KEYS = {"upi_pin", "otp", "pin", "cvv", "card_number", "password", "secret", "ssn"}


def sanitize_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Strip any forbidden credential/PII fields recursively."""
    cleaned: dict[str, Any] = {}
    for key, value in data.items():
        if key.lower() in BLOCKED_PII_KEYS:
            cleaned[key] = "[REDACTED]"
        elif isinstance(value, dict):
            cleaned[key] = sanitize_dict(value)
        else:
            cleaned[key] = value
    return cleaned


def _parse_timestamp(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, str):
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def _clamp(val: Any, low: float, high: float, default: float = 0.0) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, num))


class TelemetryProcessor:
    """Validates, normalizes, persists, and aggregates application & payment telemetry."""

    def __init__(
        self,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._redis: aioredis.Redis | None = None
        self._http_client: httpx.AsyncClient | None = None

    async def connect(self) -> None:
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
                    socket_timeout=1.5,
                )
                await client.ping()
                self._redis = client
            except Exception as exc:
                logger.warning("Redis unavailable in TelemetryProcessor (%s); continuing.", exc)
                self._redis = None

    async def close(self) -> None:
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

    def normalize_event(self, raw: dict[str, Any], header_corr_id: str | None = None) -> TelemetryEvent:
        """Normalize either PayPulseEventEnvelopeV1 or direct telemetry payload."""
        is_envelope = "event_type" in raw and "payload" in raw and isinstance(raw["payload"], dict)
        payload = sanitize_dict(raw["payload"] if is_envelope else raw)

        event_id = str(raw.get("event_id") or uuid.uuid4())
        idempotency_key = raw.get("idempotency_key")
        event_type = str(raw.get("event_type") or "telemetry.event.ingested")
        correlation_id = str(raw.get("correlation_id") or header_corr_id or f"corr-{uuid.uuid4().hex[:12]}")
        timestamp = _parse_timestamp(raw.get("timestamp"))

        service_name = str(
            payload.get("service_name")
            or raw.get("source_service")
            or raw.get("service_name")
            or "unknown-service"
        )

        # Infer category for payment transactions if omitted
        raw_cat = payload.get("category") or raw.get("category")
        if raw_cat in {c.value for c in TelemetryCategory}:
            category = raw_cat
        elif event_type.startswith("payment."):
            category = TelemetryCategory.PAYMENT.value
        else:
            category = TelemetryCategory.APPLICATION_LOG.value

        # Infer severity
        raw_sev = payload.get("severity") or raw.get("severity")
        if raw_sev in {s.value for s in TelemetrySeverity}:
            severity = raw_sev
        elif payload.get("status") in ("FAILED", "TIMEOUT"):
            severity = TelemetrySeverity.ERROR.value
        else:
            severity = TelemetrySeverity.INFO.value

        message = payload.get("message") or raw.get("message")
        if message is None and category == TelemetryCategory.PAYMENT.value:
            message = (
                f"Payment {payload.get('transaction_ref', 'unknown')} "
                f"status={payload.get('status')} latency={payload.get('latency_ms')}ms"
            )

        tags = payload.get("tags") if isinstance(payload.get("tags"), dict) else {}
        if "scenario" in payload and "scenario" not in tags:
            tags["scenario"] = str(payload["scenario"])
        if "upstream_dependency" in payload and payload["upstream_dependency"]:
            tags["upstream_dependency"] = str(payload["upstream_dependency"])

        return TelemetryEvent(
            event_id=event_id,
            idempotency_key=str(idempotency_key) if idempotency_key else None,
            event_type=event_type,
            service_name=service_name,
            category=category,
            severity=severity,
            message=str(message) if message is not None else None,
            correlation_id=correlation_id,
            payload=payload,
            tags=tags,
            timestamp=timestamp,
        )

    async def ingest_event(
        self,
        raw: dict[str, Any],
        header_corr_id: str | None = None,
    ) -> tuple[TelemetryEvent, bool]:
        """Persist a normalized event idempotently. Returns (event, created_new)."""
        event = self.normalize_event(raw, header_corr_id=header_corr_id)
        async with self._session_factory() as session:
            existing = await session.execute(
                select(TelemetryEvent).where(TelemetryEvent.event_id == event.event_id)
            )
            found = existing.scalar_one_or_none()
            if found is not None:
                return found, False

            if event.idempotency_key:
                existing_idem = await session.execute(
                    select(TelemetryEvent).where(TelemetryEvent.idempotency_key == event.idempotency_key)
                )
                found_idem = existing_idem.scalar_one_or_none()
                if found_idem is not None:
                    return found_idem, False

            session.add(event)
            await session.commit()
            await session.refresh(event)

        TELEMETRY_EVENTS_INGESTED_TOTAL.labels(
            service_name=event.service_name,
            category=event.category,
            severity=event.severity,
        ).inc()
        return event, True

    async def ingest_metric(
        self,
        raw: dict[str, Any],
        header_corr_id: str | None = None,
    ) -> TelemetryMetric:
        """Normalize and persist a service/infra metric snapshot and forward to AI pipeline."""
        is_envelope = "event_type" in raw and "payload" in raw and isinstance(raw["payload"], dict)
        payload = raw["payload"] if is_envelope else raw
        metrics_data = payload.get("metrics") if isinstance(payload.get("metrics"), dict) else payload

        service_name = str(
            payload.get("service_name")
            or raw.get("source_service")
            or raw.get("service_name")
            or "payment-service"
        )
        correlation_id = str(raw.get("correlation_id") or header_corr_id or f"corr-{uuid.uuid4().hex[:12]}")
        timestamp = _parse_timestamp(raw.get("timestamp"))
        tags = payload.get("tags") if isinstance(payload.get("tags"), dict) else {}
        scenario = tags.get("scenario") or payload.get("scenario")

        metric = TelemetryMetric(
            service_name=service_name,
            correlation_id=correlation_id,
            scenario=str(scenario) if scenario else None,
            failure_rate=_clamp(metrics_data.get("failure_rate"), 0.0, 1.0, 0.0),
            avg_latency_ms=_clamp(metrics_data.get("avg_latency_ms"), 0.0, 120000.0, 0.0),
            p95_latency_ms=_clamp(metrics_data.get("p95_latency_ms"), 0.0, 120000.0, 0.0),
            timeout_rate=_clamp(metrics_data.get("timeout_rate"), 0.0, 1.0, 0.0),
            error_rate=_clamp(metrics_data.get("error_rate", metrics_data.get("failure_rate")), 0.0, 1.0, 0.0),
            db_connection_utilization=_clamp(metrics_data.get("db_connection_utilization"), 0.0, 1.0, 0.3),
            cpu_utilization=_clamp(metrics_data.get("cpu_utilization"), 0.0, 1.0, 0.3),
            memory_utilization=_clamp(metrics_data.get("memory_utilization"), 0.0, 1.0, 0.4),
            availability=_clamp(metrics_data.get("availability"), 0.0, 1.0, 1.0),
            transaction_volume=int(max(0, int(metrics_data.get("transaction_volume", 0)))),
            tags={str(k): str(v) for k, v in tags.items()},
            timestamp=timestamp,
        )

        async with self._session_factory() as session:
            session.add(metric)
            await session.commit()
            await session.refresh(metric)

        TELEMETRY_METRICS_INGESTED_TOTAL.labels(service_name=metric.service_name).inc()
        TELEMETRY_SERVICE_AVAILABILITY.labels(service_name=metric.service_name).set(metric.availability)

        await self._emit_aggregated_telemetry(metric)
        return metric

    async def _emit_aggregated_telemetry(self, metric: TelemetryMetric) -> None:
        """Publish aggregated telemetry to Redis Streams and notify AI Engine."""
        envelope = {
            "event_id": str(uuid.uuid4()),
            "event_type": "telemetry.metric.aggregated",
            "schema_version": "1.0.0",
            "timestamp": metric.timestamp.astimezone(timezone.utc).isoformat(),
            "source_service": self._settings.service_name,
            "correlation_id": metric.correlation_id,
            "idempotency_key": f"tel-metric-{metric.id}",
            "payload": {
                "service_name": metric.service_name,
                "category": "service_metric",
                "severity": "CRITICAL" if metric.failure_rate >= 0.1 or metric.availability < 0.9 else "INFO",
                "metrics": {
                    "failure_rate": metric.failure_rate,
                    "avg_latency_ms": metric.avg_latency_ms,
                    "p95_latency_ms": metric.p95_latency_ms,
                    "timeout_rate": metric.timeout_rate,
                    "error_rate": metric.error_rate,
                    "db_connection_utilization": metric.db_connection_utilization,
                    "cpu_utilization": metric.cpu_utilization,
                    "memory_utilization": metric.memory_utilization,
                    "availability": metric.availability,
                    "transaction_volume": metric.transaction_volume,
                },
                "tags": metric.tags,
            },
        }

        if self._redis is not None:
            try:
                await self._redis.xadd(
                    self._settings.telemetry_stream_key,
                    {"event": json.dumps(envelope)},
                    maxlen=10000,
                    approximate=True,
                )
            except Exception as exc:
                logger.warning("Failed publishing aggregated telemetry to Redis: %s", exc)

        # Trigger AI Engine on anomalous/elevated snapshots (or let AI Engine decide)
        should_trigger = (
            self._settings.ai_trigger_enabled
            and self._http_client is not None
            and (
                metric.failure_rate >= 0.05
                or metric.p95_latency_ms >= 500.0
                or metric.db_connection_utilization >= 0.80
                or metric.availability < 0.95
            )
        )
        if should_trigger:
            await self._trigger_ai_analysis(metric)

    async def _trigger_ai_analysis(self, metric: TelemetryMetric) -> None:
        if self._http_client is None:
            return
        url = f"{self._settings.ai_engine_url.rstrip('/')}/api/v1/ai/analyze"
        headers = {
            self._settings.correlation_id_header: metric.correlation_id,
            "X-Internal-Service-Token": self._settings.internal_service_token,
        }
        body = {
            "service_name": metric.service_name,
            "correlation_id": metric.correlation_id,
            "scenario": metric.scenario,
            "current_observation": {
                "failure_rate": metric.failure_rate,
                "avg_latency_ms": metric.avg_latency_ms,
                "p95_latency_ms": metric.p95_latency_ms,
                "timeout_rate": metric.timeout_rate,
                "error_rate": metric.error_rate,
                "db_connection_utilization": metric.db_connection_utilization,
                "cpu_utilization": metric.cpu_utilization,
                "memory_utilization": metric.memory_utilization,
                "availability": metric.availability,
                "transaction_volume": metric.transaction_volume,
            },
        }
        for _ in range(max(1, self._settings.http_max_retries)):
            try:
                resp = await self._http_client.post(url, json=body, headers=headers)
                if resp.status_code < 300:
                    return
            except Exception as exc:
                logger.debug("AI Engine trigger skipped/failed: %s", exc)

    async def compute_service_health(self, session: AsyncSession) -> list[ServiceHealthItem]:
        """Compute latest health state per tracked service."""
        rows = (
            await session.execute(
                select(TelemetryMetric).order_by(desc(TelemetryMetric.timestamp), desc(TelemetryMetric.id)).limit(500)
            )
        ).scalars().all()

        latest_by_service: dict[str, TelemetryMetric] = {}
        for row in rows:
            if row.service_name not in latest_by_service:
                latest_by_service[row.service_name] = row

        items: list[ServiceHealthItem] = []
        for service_name, m in sorted(latest_by_service.items()):
            if m.availability < 0.85 or m.failure_rate >= 0.15 or m.db_connection_utilization >= 0.90:
                status = "CRITICAL"
            elif m.failure_rate >= 0.04 or m.p95_latency_ms >= 500.0 or m.db_connection_utilization >= 0.75:
                status = "DEGRADED"
            else:
                status = "HEALTHY"

            items.append(
                ServiceHealthItem(
                    service_name=service_name,
                    status=status,
                    availability=m.availability,
                    failure_rate=m.failure_rate,
                    avg_latency_ms=m.avg_latency_ms,
                    p95_latency_ms=m.p95_latency_ms,
                    db_connection_utilization=m.db_connection_utilization,
                    cpu_utilization=m.cpu_utilization,
                    memory_utilization=m.memory_utilization,
                    last_seen=m.timestamp,
                    active_scenario=m.scenario,
                )
            )
        return items

    @staticmethod
    def aggregate_metrics_summary(metrics: list[TelemetryMetric]) -> dict[str, Any]:
        """Compute rolling window summary over a list of metric snapshots."""
        if not metrics:
            return {
                "count": 0,
                "avg_failure_rate": 0.0,
                "avg_latency_ms": 0.0,
                "max_p95_latency_ms": 0.0,
                "avg_db_utilization": 0.0,
                "min_availability": 1.0,
                "total_volume": 0,
            }
        n = len(metrics)
        return {
            "count": n,
            "avg_failure_rate": round(sum(m.failure_rate for m in metrics) / n, 4),
            "avg_latency_ms": round(sum(m.avg_latency_ms for m in metrics) / n, 2),
            "max_p95_latency_ms": round(max(m.p95_latency_ms for m in metrics), 2),
            "avg_db_utilization": round(sum(m.db_connection_utilization for m in metrics) / n, 4),
            "min_availability": round(min(m.availability for m in metrics), 4),
            "total_volume": sum(m.transaction_volume for m in metrics),
        }

    @staticmethod
    def window_cutoff(window_minutes: int | None) -> datetime | None:
        if window_minutes is None or window_minutes <= 0:
            return None
        return datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
