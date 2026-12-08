"""FastAPI entrypoint for PayPulse AI Payment Service."""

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

from app.api.routes import router as payments_router
from app.config import get_settings
from app.db import async_session_factory, check_db_health, engine, init_db
from app.events import PaymentEventPublisher
from app.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL
from app.models.payment import HealthStatusResponse
from app.simulator.engine import PaymentSimulator

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("payment-service")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB schema, event publisher, and deterministic payment simulator."""
    await init_db()
    publisher = PaymentEventPublisher(settings)
    await publisher.connect()
    simulator = PaymentSimulator(settings, async_session_factory, publisher)
    await simulator.initialize()

    app.state.publisher = publisher
    app.state.simulator = simulator

    if settings.auto_start_simulator:
        await simulator.start()

    logger.info("Payment Service initialized (env=%s)", settings.environment)
    try:
        yield
    finally:
        await simulator.stop()
        await publisher.close()
        await engine.dispose()
        logger.info("Payment Service shut down cleanly.")


app = FastAPI(
    title="PayPulse AI — Payment Service",
    description="Synthetic payment transaction engine and deterministic scenario simulator.",
    version=settings.service_version,
    lifespan=lifespan,
)

FastAPIInstrumentor.instrument_app(app)


@app.middleware("http")
async def correlation_and_metrics_middleware(request: Request, call_next) -> Response:
    """Propagate X-Correlation-ID and record Prometheus HTTP metrics."""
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
    """Liveness endpoint."""
    return HealthStatusResponse(
        status="healthy",
        service=settings.service_name,
        version=settings.service_version,
        timestamp=datetime.now(timezone.utc),
        checks={"process": "ok"},
    )


@app.get("/ready", response_model=HealthStatusResponse, tags=["health"])
async def ready(request: Request, response: Response) -> HealthStatusResponse:
    """Readiness endpoint checking database and optional Redis connectivity."""
    db_ok = await check_db_health()
    publisher: PaymentEventPublisher = request.app.state.publisher
    redis_ok = await publisher.check_redis_health()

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
    """Prometheus scrape endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


app.include_router(payments_router)
