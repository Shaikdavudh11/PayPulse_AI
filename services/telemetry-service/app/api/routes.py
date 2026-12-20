"""REST API endpoints for Telemetry Service."""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Body, Depends, Query, Request, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.models.telemetry import (
    ServiceHealthListResponse,
    TelemetryEvent,
    TelemetryEventListResponse,
    TelemetryEventOut,
    TelemetryMetric,
    TelemetryMetricListResponse,
    TelemetryMetricOut,
)
from app.processors.normalizer import TelemetryProcessor

router = APIRouter(prefix="/api/v1/telemetry", tags=["telemetry"])


def get_processor(request: Request) -> TelemetryProcessor:
    return request.app.state.processor


@router.post("/events", response_model=TelemetryEventOut, status_code=status.HTTP_201_CREATED)
async def ingest_telemetry_event(
    request: Request,
    payload: dict[str, Any] = Body(...),
    processor: TelemetryProcessor = Depends(get_processor),
) -> TelemetryEventOut:
    """Ingest, validate, sanitize, and normalize a telemetry event."""
    corr_id = getattr(request.state, "correlation_id", None)
    event, _ = await processor.ingest_event(payload, header_corr_id=corr_id)
    return TelemetryEventOut.model_validate(event)


@router.post("/metrics", response_model=TelemetryMetricOut, status_code=status.HTTP_201_CREATED)
async def ingest_telemetry_metric(
    request: Request,
    payload: dict[str, Any] = Body(...),
    processor: TelemetryProcessor = Depends(get_processor),
) -> TelemetryMetricOut:
    """Ingest a service or infrastructure metric snapshot."""
    corr_id = getattr(request.state, "correlation_id", None)
    metric = await processor.ingest_metric(payload, header_corr_id=corr_id)
    return TelemetryMetricOut.model_validate(metric)


@router.get("/metrics", response_model=TelemetryMetricListResponse)
async def list_telemetry_metrics(
    service: str | None = Query(default=None),
    window_minutes: int | None = Query(default=60, ge=1, le=10080),
    limit: int = Query(default=100, ge=1, le=1000),
    session: AsyncSession = Depends(get_db_session),
) -> TelemetryMetricListResponse:
    """Retrieve historical time-series metrics and rolling window aggregation."""
    stmt = select(TelemetryMetric)
    if service:
        stmt = stmt.where(TelemetryMetric.service_name == service)
    cutoff = TelemetryProcessor.window_cutoff(window_minutes)
    if cutoff is not None:
        stmt = stmt.where(TelemetryMetric.timestamp >= cutoff)

    rows = (
        await session.execute(stmt.order_by(desc(TelemetryMetric.timestamp), desc(TelemetryMetric.id)).limit(limit))
    ).scalars().all()

    summary = TelemetryProcessor.aggregate_metrics_summary(list(rows))
    return TelemetryMetricListResponse(
        items=[TelemetryMetricOut.model_validate(r) for r in rows],
        total=len(rows),
        aggregated_summary=summary,
    )


@router.get("/services", response_model=ServiceHealthListResponse)
async def list_service_health(
    session: AsyncSession = Depends(get_db_session),
    processor: TelemetryProcessor = Depends(get_processor),
) -> ServiceHealthListResponse:
    """Return latest health and resource utilization snapshot per tracked service."""
    services = await processor.compute_service_health(session)
    return ServiceHealthListResponse(
        services=services,
        total_services=len(services),
        generated_at=datetime.now(timezone.utc),
    )


@router.get("/events", response_model=TelemetryEventListResponse)
async def list_telemetry_events(
    service_name: str | None = Query(default=None),
    category: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    correlation_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db_session),
) -> TelemetryEventListResponse:
    """Query normalized telemetry events with optional filters."""
    base_stmt = select(TelemetryEvent)
    count_stmt = select(func.count(TelemetryEvent.id))

    if service_name:
        base_stmt = base_stmt.where(TelemetryEvent.service_name == service_name)
        count_stmt = count_stmt.where(TelemetryEvent.service_name == service_name)
    if category:
        base_stmt = base_stmt.where(TelemetryEvent.category == category)
        count_stmt = count_stmt.where(TelemetryEvent.category == category)
    if severity:
        base_stmt = base_stmt.where(TelemetryEvent.severity == severity)
        count_stmt = count_stmt.where(TelemetryEvent.severity == severity)
    if correlation_id:
        base_stmt = base_stmt.where(TelemetryEvent.correlation_id == correlation_id)
        count_stmt = count_stmt.where(TelemetryEvent.correlation_id == correlation_id)

    total = int((await session.execute(count_stmt)).scalar_one() or 0)
    rows = (
        await session.execute(
            base_stmt.order_by(desc(TelemetryEvent.timestamp), desc(TelemetryEvent.id))
            .offset(offset)
            .limit(limit)
        )
    ).scalars().all()

    return TelemetryEventListResponse(
        items=[TelemetryEventOut.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/slo")
async def get_slo_status(
    service: str = Query(default="payment-service"),
    availability_target: float = Query(default=99.5, ge=50.0, le=99.99),
    p95_latency_target_ms: float = Query(default=250.0, ge=10.0, le=30000.0),
    window_minutes: int = Query(default=60, ge=1, le=10080),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Compute live SLO compliance, error budget remaining, burn rate, and deployment freeze status."""
    stmt = select(TelemetryMetric).where(TelemetryMetric.service_name == service)
    cutoff = TelemetryProcessor.window_cutoff(window_minutes)
    if cutoff is not None:
        stmt = stmt.where(TelemetryMetric.timestamp >= cutoff)

    rows = (
        await session.execute(stmt.order_by(desc(TelemetryMetric.timestamp), desc(TelemetryMetric.id)).limit(100))
    ).scalars().all()

    allowed_error_rate = max(0.0001, (100.0 - availability_target) / 100.0)
    if not rows:
        return {
            "service_name": service,
            "window_minutes": window_minutes,
            "availability_target_pct": availability_target,
            "p95_latency_target_ms": p95_latency_target_ms,
            "current_success_rate_pct": 100.0,
            "avg_p95_latency_ms": 0.0,
            "latency_slo_met": True,
            "error_budget_consumed_pct": 0.0,
            "error_budget_remaining_pct": 100.0,
            "burn_rate": 0.0,
            "slo_status": "HEALTHY",
            "deployment_frozen": False,
            "sample_count": 0,
            "recommendation": "No degradation detected. Releases are permitted.",
            "history": [],
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    n = len(rows)
    avg_failure_rate = sum(r.failure_rate for r in rows) / n
    current_success_rate = round((1.0 - avg_failure_rate) * 100.0, 2)
    avg_p95 = round(sum(r.p95_latency_ms for r in rows) / n, 2)
    burn_rate = round(avg_failure_rate / allowed_error_rate, 2)
    consumed_pct = round(min(100.0, (avg_failure_rate / allowed_error_rate) * 100.0), 2)
    remaining_pct = round(max(0.0, 100.0 - consumed_pct), 2)
    latency_slo_met = avg_p95 <= p95_latency_target_ms
    deployment_frozen = bool(burn_rate >= 6.0 or remaining_pct <= 10.0)

    if deployment_frozen:
        slo_status = "CRITICAL_BURN"
        recommendation = "Freeze non-emergency deployments immediately. Mitigate active incident before resuming releases."
    elif burn_rate >= 2.0 or not latency_slo_met:
        slo_status = "WARNING_BURN"
        recommendation = "Monitor closely and pause risky canary promotions until burn rate falls below 2.0x."
    else:
        slo_status = "HEALTHY"
        recommendation = "Error budget is healthy. Safe to continue normal deployment cadence."

    history = [
        {
            "timestamp": r.timestamp.isoformat(),
            "success_rate_pct": round((1.0 - r.failure_rate) * 100.0, 2),
            "p95_latency_ms": round(r.p95_latency_ms, 2),
            "burn_rate": round(r.failure_rate / allowed_error_rate, 2),
            "scenario": r.scenario,
        }
        for r in reversed(rows[:25])
    ]

    return {
        "service_name": service,
        "window_minutes": window_minutes,
        "availability_target_pct": availability_target,
        "p95_latency_target_ms": p95_latency_target_ms,
        "current_success_rate_pct": current_success_rate,
        "avg_p95_latency_ms": avg_p95,
        "latency_slo_met": latency_slo_met,
        "error_budget_consumed_pct": consumed_pct,
        "error_budget_remaining_pct": remaining_pct,
        "burn_rate": burn_rate,
        "slo_status": slo_status,
        "deployment_frozen": deployment_frozen,
        "sample_count": n,
        "recommendation": recommendation,
        "history": history,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
