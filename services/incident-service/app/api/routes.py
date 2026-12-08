"""REST API endpoints for Incident Management Service."""

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.events import IncidentEventCoordinator
from app.models.incident import (
    Incident,
    IncidentApproveRequest,
    IncidentCreateRequest,
    IncidentListResponse,
    IncidentOut,
    IncidentRemediateRequest,
    IncidentReportResponse,
    IncidentSeverity,
    IncidentStatus,
    IncidentUpdateRequest,
)
from app.reports.generator import build_incident_report
from app.workflows.lifecycle import IncidentWorkflowService

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])


def get_workflow(request: Request) -> IncidentWorkflowService:
    return request.app.state.workflow


def get_event_coordinator(request: Request) -> IncidentEventCoordinator:
    return request.app.state.event_coordinator


@router.get("", response_model=IncidentListResponse)
async def list_incidents(
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    severity: IncidentSeverity | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db_session),
) -> IncidentListResponse:
    """List incidents with active and critical counts."""
    base_stmt = select(Incident)
    count_stmt = select(func.count(Incident.id))

    if status_filter is not None:
        base_stmt = base_stmt.where(Incident.status == status_filter.value)
        count_stmt = count_stmt.where(Incident.status == status_filter.value)
    if severity is not None:
        base_stmt = base_stmt.where(Incident.severity == severity.value)
        count_stmt = count_stmt.where(Incident.severity == severity.value)

    total = int((await session.execute(count_stmt)).scalar_one() or 0)
    active_count = int(
        (
            await session.execute(
                select(func.count(Incident.id)).where(Incident.status != IncidentStatus.RESOLVED.value)
            )
        ).scalar_one()
        or 0
    )
    critical_count = int(
        (
            await session.execute(
                select(func.count(Incident.id)).where(
                    Incident.status != IncidentStatus.RESOLVED.value,
                    Incident.severity == IncidentSeverity.CRITICAL.value,
                )
            )
        ).scalar_one()
        or 0
    )

    rows = (
        await session.execute(
            base_stmt.order_by(desc(Incident.detected_at), desc(Incident.id))
            .offset(offset)
            .limit(limit)
        )
    ).scalars().all()

    return IncidentListResponse(
        items=[IncidentOut.model_validate(r) for r in rows],
        total=total,
        active_count=active_count,
        critical_count=critical_count,
    )


@router.get("/{incident_id}", response_model=IncidentOut)
async def get_incident(
    incident_id: str,
    session: AsyncSession = Depends(get_db_session),
    workflow: IncidentWorkflowService = Depends(get_workflow),
) -> IncidentOut:
    incident = await workflow.get_by_id(session, incident_id)
    return IncidentOut.model_validate(incident)


@router.post("", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
async def create_incident(
    request: Request,
    response: Response,
    body: IncidentCreateRequest,
    session: AsyncSession = Depends(get_db_session),
    workflow: IncidentWorkflowService = Depends(get_workflow),
    coordinator: IncidentEventCoordinator = Depends(get_event_coordinator),
) -> IncidentOut:
    """Create or deduplicate an incident."""
    if not body.correlation_id:
        body.correlation_id = getattr(request.state, "correlation_id", None)
    incident, created = await workflow.create_or_deduplicate(session, body)
    if not created:
        response.status_code = status.HTTP_200_OK
    await coordinator.publish_lifecycle_event(incident)
    return IncidentOut.model_validate(incident)


@router.patch("/{incident_id}", response_model=IncidentOut)
async def update_incident(
    incident_id: str,
    request: Request,
    body: IncidentUpdateRequest,
    session: AsyncSession = Depends(get_db_session),
    workflow: IncidentWorkflowService = Depends(get_workflow),
    coordinator: IncidentEventCoordinator = Depends(get_event_coordinator),
) -> IncidentOut:
    corr_id = getattr(request.state, "correlation_id", None)
    incident = await workflow.update_incident(session, incident_id, body, correlation_id=corr_id)
    await coordinator.publish_lifecycle_event(incident)
    return IncidentOut.model_validate(incident)


@router.post("/{incident_id}/approve", response_model=IncidentOut)
async def approve_incident(
    incident_id: str,
    request: Request,
    body: IncidentApproveRequest,
    session: AsyncSession = Depends(get_db_session),
    workflow: IncidentWorkflowService = Depends(get_workflow),
    coordinator: IncidentEventCoordinator = Depends(get_event_coordinator),
) -> IncidentOut:
    """Record mandatory human SRE approval before simulated remediation."""
    corr_id = getattr(request.state, "correlation_id", None)
    incident = await workflow.approve_incident(session, incident_id, body, correlation_id=corr_id)
    await coordinator.publish_lifecycle_event(incident)
    return IncidentOut.model_validate(incident)


@router.post("/{incident_id}/remediate", response_model=IncidentOut)
async def remediate_incident(
    incident_id: str,
    request: Request,
    body: IncidentRemediateRequest | None = None,
    session: AsyncSession = Depends(get_db_session),
    workflow: IncidentWorkflowService = Depends(get_workflow),
    coordinator: IncidentEventCoordinator = Depends(get_event_coordinator),
) -> IncidentOut:
    """Execute simulated recovery action against synthetic payment-service and verify recovery."""
    corr_id = getattr(request.state, "correlation_id", None)
    req = body or IncidentRemediateRequest()
    incident = await workflow.remediate_incident(session, incident_id, req, correlation_id=corr_id)
    await coordinator.publish_lifecycle_event(incident)
    return IncidentOut.model_validate(incident)


@router.get("/{incident_id}/report", response_model=IncidentReportResponse)
async def get_incident_report(
    incident_id: str,
    format: str = Query(default="json", pattern="^(json|markdown)$"),
    session: AsyncSession = Depends(get_db_session),
    workflow: IncidentWorkflowService = Depends(get_workflow),
):
    """Generate a structured JSON or Markdown post-incident report."""
    incident = await workflow.get_by_id(session, incident_id)
    report = build_incident_report(incident)
    if format == "markdown":
        return PlainTextResponse(content=report.markdown_report, media_type="text/markdown")
    return report
