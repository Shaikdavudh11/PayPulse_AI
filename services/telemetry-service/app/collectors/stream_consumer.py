"""Background Redis Streams consumer for payment and telemetry events."""

import asyncio
import json
import logging
import socket

import redis.asyncio as aioredis
from redis.exceptions import ResponseError

from app.config import Settings
from app.processors.normalizer import TelemetryProcessor

logger = logging.getLogger("telemetry-service.consumer")


class TelemetryStreamConsumer:
    """Consumes payment and metric events from Redis Streams into TelemetryProcessor."""

    def __init__(self, settings: Settings, processor: TelemetryProcessor) -> None:
        self._settings = settings
        self._processor = processor
        self._running = False
        self._task: asyncio.Task | None = None
        self._redis: aioredis.Redis | None = None
        self._consumer_name = f"tel-{socket.gethostname()}"

    async def start(self) -> None:
        if not self._settings.enable_stream_consumer or self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._consume_loop())

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    async def _ensure_group(self, client: aioredis.Redis) -> None:
        try:
            await client.xgroup_create(
                name=self._settings.payment_stream_key,
                groupname=self._settings.consumer_group_name,
                id="0",
                mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def _consume_loop(self) -> None:
        while self._running:
            try:
                if self._redis is None:
                    client = aioredis.from_url(
                        self._settings.redis_url,
                        encoding="utf-8",
                        decode_responses=True,
                        socket_connect_timeout=2.0,
                        socket_timeout=5.0,
                    )
                    await client.ping()
                    await self._ensure_group(client)
                    self._redis = client
                    logger.info("TelemetryStreamConsumer connected to %s", self._settings.payment_stream_key)

                records = await self._redis.xreadgroup(
                    groupname=self._settings.consumer_group_name,
                    consumername=self._consumer_name,
                    streams={self._settings.payment_stream_key: ">"},
                    count=25,
                    block=1000,
                )
                if not records:
                    continue

                for _stream_name, entries in records:
                    for entry_id, fields in entries:
                        raw_json = fields.get("event")
                        if raw_json:
                            try:
                                event_obj = json.loads(raw_json)
                                event_type = event_obj.get("event_type", "")
                                if event_type == "telemetry.metric.ingested":
                                    await self._processor.ingest_metric(event_obj)
                                else:
                                    await self._processor.ingest_event(event_obj)
                            except Exception as exc:
                                logger.warning("Failed to process stream entry %s: %s", entry_id, exc)
                        await self._redis.xack(
                            self._settings.payment_stream_key,
                            self._settings.consumer_group_name,
                            entry_id,
                        )
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.debug("Stream consumer retry after error: %s", exc)
                if self._redis is not None:
                    await self._redis.aclose()
                    self._redis = None
                await asyncio.sleep(3.0)
