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
