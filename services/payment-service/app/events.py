"""Broker-independent event emitter for Payment Service telemetry."""

from datetime import datetime, timezone
import json
import logging
from typing import Any
import uuid

import httpx
import redis.asyncio as aioredis

from app.config import Settings
from app.models.payment import PaymentScenario, PaymentTransaction
from app.scenarios.definitions import SCENARIO_PROFILES

logger = logging.getLogger("payment-service.events")


class PaymentEventPublisher:
    """Publishes versioned payment & telemetry events to Redis Streams and/or Telemetry Service."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._redis: aioredis.Redis | None = None
        self._http_client: httpx.AsyncClient | None = None

    async def connect(self) -> None:
        """Initialize Redis and HTTP clients lazily."""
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
                logger.warning("Redis unavailable during connect (%s); continuing without stream.", exc)
                self._redis = None

    async def close(self) -> None:
        """Cleanly close network clients."""
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
        if self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None

    async def check_redis_health(self) -> bool:
        """Check Redis connectivity for readiness checks."""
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

    def build_payment_event(self, txn: PaymentTransaction) -> dict[str, Any]:
        """Build PayPulseEventEnvelopeV1 wrapping PaymentTransactionEventV1."""
        return {
            "event_id": str(uuid.uuid4()),
            "event_type": "payment.transaction.completed",
            "schema_version": "1.0.0",
            "timestamp": txn.created_at.astimezone(timezone.utc).isoformat(),
            "source_service": self._settings.service_name,
            "correlation_id": txn.correlation_id,
            "idempotency_key": f"pay-{txn.transaction_ref}",
            "payload": {
                "transaction_ref": txn.transaction_ref,
                "amount": txn.amount,
                "currency": txn.currency,
                "payment_method": txn.payment_method,
                "status": txn.status,
                "error_code": txn.error_code,
                "latency_ms": txn.latency_ms,
                "scenario": txn.scenario,
                "merchant_category": txn.merchant_category,
                "upstream_dependency": txn.upstream_dependency,
            },
        }

    def build_batch_telemetry_snapshot(
        self,
        transactions: list[PaymentTransaction],
        scenario: PaymentScenario,
        correlation_id: str,
    ) -> dict[str, Any]:
        """Build a normalized service/infra metric snapshot corresponding to a simulated batch."""
        profile = SCENARIO_PROFILES[scenario]
        total = len(transactions)
        if total == 0:
            failure_rate = 0.0
            timeout_rate = 0.0
            avg_latency = 0.0
            p95_latency = 0.0
        else:
            failed = sum(1 for t in transactions if t.status in ("FAILED", "TIMEOUT"))
            timeouts = sum(1 for t in transactions if t.status == "TIMEOUT")
            latencies = sorted(t.latency_ms for t in transactions)
            p95_idx = min(len(latencies) - 1, int(0.95 * (len(latencies) - 1)))
            failure_rate = round(failed / total, 4)
            timeout_rate = round(timeouts / total, 4)
            avg_latency = round(sum(latencies) / total, 2)
            p95_latency = round(latencies[p95_idx], 2)

        return {
            "event_id": str(uuid.uuid4()),
            "event_type": "telemetry.metric.ingested",
            "schema_version": "1.0.0",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source_service": self._settings.service_name,
            "correlation_id": correlation_id,
            "idempotency_key": f"batch-{correlation_id}-{total}",
            "payload": {
                "service_name": self._settings.service_name,
                "category": "service_metric",
                "severity": profile.severity,
                "message": f"Scenario={scenario.value} batch={total} failure_rate={failure_rate:.2%}",
                "metrics": {
                    "failure_rate": failure_rate,
                    "avg_latency_ms": avg_latency,
                    "p95_latency_ms": p95_latency,
                    "timeout_rate": timeout_rate,
                    "error_rate": failure_rate,
                    "db_connection_utilization": profile.db_connection_utilization,
                    "cpu_utilization": profile.cpu_utilization,
                    "memory_utilization": profile.memory_utilization,
                    "availability": profile.service_availability,
                    "transaction_volume": total,
                },
                "tags": {
                    "scenario": scenario.value,
                    "upstream_dependency": profile.upstream_dependency or "none",
                },
            },
        }

    async def publish_batch(
        self,
        transactions: list[PaymentTransaction],
        scenario: PaymentScenario,
        correlation_id: str,
    ) -> int:
        """Emit payment events and a correlated metric snapshot with bounded retries."""
        if not self._settings.payment_telemetry_enabled or not transactions:
            return 0

        emitted = 0
        events = [self.build_payment_event(t) for t in transactions]
        snapshot = self.build_batch_telemetry_snapshot(transactions, scenario, correlation_id)

        # 1. Publish to Redis Streams when connected
        if self._redis is not None:
            try:
                async with self._redis.pipeline(transaction=False) as pipe:
                    for evt in events:
                        pipe.xadd(
                            self._settings.telemetry_stream_key,
                            {"event": json.dumps(evt)},
                            maxlen=10000,
                            approximate=True,
                        )
                    pipe.xadd(
                        self._settings.telemetry_stream_key,
                        {"event": json.dumps(snapshot)},
                        maxlen=10000,
                        approximate=True,
                    )
                    await pipe.execute()
                emitted += len(events) + 1
            except Exception as exc:
                logger.warning("Failed to publish events to Redis Streams: %s", exc)

        # 2. Best-effort bounded HTTP delivery to Telemetry Service
        if self._http_client is not None:
            await self._post_telemetry_with_retry(
                "/api/v1/telemetry/events",
                events[-1],
                correlation_id,
            )
            ok = await self._post_telemetry_with_retry(
                "/api/v1/telemetry/metrics",
                snapshot,
                correlation_id,
            )
            if ok and emitted == 0:
                emitted += len(events) + 1

        return emitted if emitted > 0 else len(events)

    async def _post_telemetry_with_retry(
        self,
        path: str,
        payload: dict[str, Any],
        correlation_id: str,
    ) -> bool:
        """Bounded HTTP delivery to Telemetry Service (no infinite retry loops)."""
        if self._http_client is None:
            return False
        url = f"{self._settings.telemetry_service_url.rstrip('/')}{path}"
        headers = {
            self._settings.correlation_id_header: correlation_id,
            "X-Internal-Service-Token": self._settings.internal_service_token,
        }
        attempts = max(1, self._settings.http_max_retries)
        for attempt in range(1, attempts + 1):
            try:
                resp = await self._http_client.post(url, json=payload, headers=headers)
                if resp.status_code < 300:
                    return True
                logger.debug("Telemetry POST %s returned %s (attempt %s)", path, resp.status_code, attempt)
            except Exception as exc:
                logger.debug("Telemetry POST %s failed (attempt %s): %s", path, attempt, exc)
        return False
