"""FastAPI entrypoint for PayPulse AI Telemetry Service."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
import time
import uuid

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.api.routes import router as telemetry_router
from app.collectors.stream_consumer import TelemetryStreamConsumer
from app.config import get_settings
from app.db import async_session_factory, check_db_health, engine, init_db
from app.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL
from app.models.telemetry import HealthStatusResponse
from app.processors.normalizer import TelemetryProcessor

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("telemetry-service")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize telemetry DB schema, processor, and optional Redis Streams consumer."""
    await init_db()
    processor = TelemetryProcessor(settings, async_session_factory)
    await processor.connect()
    consumer = TelemetryStreamConsumer(settings, processor)
    await consumer.start()

    app.state.processor = processor
    app.state.consumer = consumer

    logger.info("Telemetry Service initialized (env=%s)", settings.environment)
    try:
        yield
    finally:
        await consumer.stop()
        await processor.close()
        await engine.dispose()
        logger.info("Telemetry Service shut down cleanly.")


app = FastAPI(
    title="PayPulse AI — Telemetry Service",
    description="Application, payment, and infrastructure telemetry ingestion, normalization, and aggregation.",
    version=settings.service_version,
    lifespan=lifespan,
)

FastAPIInstrumentor.instrument_app(app)


@app.middleware("http")
async def correlation_and_metrics_middleware(request: Request, call_next) -> Response:
    corr_header = settings.correlation_id_header
    correlation_id = request.headers.get(corr_header) or f"corr-{uuid.uuid4().hex[:12]}"
    request.state.correlation_id = correlation_id

    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start

    route_path = request.url.path
    HTTP_REQUESTS_TOTAL.labels(
        service=settings.service_name,
        method=request.method,
        path=route_path,
        status_code=str(response.status_code),
    ).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(
        service=settings.service_name,
        method=request.method,
        path=route_path,
    ).observe(elapsed)

    response.headers[corr_header] = correlation_id
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    corr_id = getattr(request.state, "correlation_id", "unknown")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error_code": f"HTTP_{exc.status_code}",
            "message": str(exc.detail),
            "correlation_id": corr_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "details": None,
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    corr_id = getattr(request.state, "correlation_id", "unknown")
    return JSONResponse(
        status_code=422,
        content={
            "error_code": "VALIDATION_ERROR",
            "message": "Request validation failed.",
            "correlation_id": corr_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "details": exc.errors(),
        },
    )


@app.get("/health", response_model=HealthStatusResponse, tags=["health"])
async def health() -> HealthStatusResponse:
    return HealthStatusResponse(
        status="healthy",
        service=settings.service_name,
        version=settings.service_version,
        timestamp=datetime.now(timezone.utc),
        checks={"process": "ok"},
    )


@app.get("/ready", response_model=HealthStatusResponse, tags=["health"])
async def ready(request: Request, response: Response) -> HealthStatusResponse:
    db_ok = await check_db_health()
    processor: TelemetryProcessor = request.app.state.processor
    redis_ok = await processor.check_redis_health()

    overall = "ready" if db_ok else "unhealthy"
    if not db_ok:
        response.status_code = 503

    return HealthStatusResponse(
        status=overall,
        service=settings.service_name,
        version=settings.service_version,
        timestamp=datetime.now(timezone.utc),
        checks={
            "database": "ok" if db_ok else "failed",
            "redis": "ok" if redis_ok else "degraded",
        },
    )


@app.get("/metrics", tags=["observability"])
async def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


app.include_router(telemetry_router)
