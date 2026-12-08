"""REST API endpoints for PayPulse AI Engine."""

import uuid
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.events import AIPipelineCoordinator
from app.models.ai import (
    AIInsight,
    AIInsightOut,
    AIInsightsListResponse,
    AIRCAOutput,
    AnalyzeRequest,
    AnalyzeResponse,
    AnomalyDetectRequest,
    AnomalyDetectResponse,
    RecommendationsRequest,
    RecommendationsResponse,
    RootCauseRequest,
)

router = APIRouter(prefix="/api/v1/ai", tags=["ai-engine"])


def get_coordinator(request: Request) -> AIPipelineCoordinator:
    return request.app.state.coordinator


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_telemetry(
    request: Request,
    body: AnalyzeRequest,
    coordinator: AIPipelineCoordinator = Depends(get_coordinator),
) -> AnalyzeResponse:
    """Run full AI pipeline: anomaly detection -> correlation -> RCA -> recommendations."""
    if not body.correlation_id:
        body.correlation_id = getattr(request.state, "correlation_id", None)
    return await coordinator.run_full_analysis(body)


@router.post("/anomalies/detect", response_model=AnomalyDetectResponse)
async def detect_anomalies(
    body: AnomalyDetectRequest,
    coordinator: AIPipelineCoordinator = Depends(get_coordinator),
) -> AnomalyDetectResponse:
    """Run Scikit-learn IsolationForest + Z-score anomaly detection."""
    return coordinator.detector.detect(
        service_name=body.service_name,
        current=body.current_observation,
        baseline=body.baseline_observations or None,
    )


@router.post("/root-cause", response_model=AIRCAOutput)
async def root_cause_analysis(
    request: Request,
    body: RootCauseRequest,
    coordinator: AIPipelineCoordinator = Depends(get_coordinator),
) -> AIRCAOutput:
    """Perform evidence-grounded RCA (configurable LLM with deterministic fallback)."""
    corr_id = body.correlation_id or getattr(request.state, "correlation_id", f"corr-{uuid.uuid4().hex[:10]}")
    anomaly = body.anomaly_result or coordinator.detector.detect(
        service_name=body.service_name,
        current=body.observation,
    )
    correlation = await coordinator.correlator.correlate(
        service_name=body.service_name,
        correlation_id=corr_id,
        observation=body.observation,
        anomaly=anomaly,
        logs=body.logs,
        error_codes=body.error_codes,
        deployment_recent=body.deployment_recent,
    )
    det_rca, _, _ = coordinator.rca_engine.analyze(
        service_name=body.service_name,
        observation=body.observation,
        anomaly=anomaly,
        correlation=correlation,
    )
    if anomaly.anomaly_detected and coordinator.llm.is_enabled:
        llm_rca = await coordinator.llm.generate_validated_rca(
            service_name=body.service_name,
            observation=body.observation,
            anomaly=anomaly,
            correlation=correlation,
            runbook_actions=det_rca.recommended_actions,
        )
        if llm_rca is not None:
            return llm_rca
    return det_rca


@router.post("/recommendations", response_model=RecommendationsResponse)
async def get_recommendations(
    body: RecommendationsRequest,
    coordinator: AIPipelineCoordinator = Depends(get_coordinator),
) -> RecommendationsResponse:
    """Retrieve runbook-backed context-aware recovery recommendations."""
    return coordinator.recommender.recommend(
        probable_root_cause=body.probable_root_cause,
        service_name=body.service_name,
        observation=body.observation,
        error_codes=body.error_codes,
    )


@router.get("/insights", response_model=AIInsightsListResponse)
async def list_insights(
    service_name: str | None = Query(default=None),
    anomaly_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db_session),
) -> AIInsightsListResponse:
    """List recent AI anomaly and RCA insights."""
    base_stmt = select(AIInsight)
    count_stmt = select(func.count(AIInsight.id))
    if service_name:
        base_stmt = base_stmt.where(AIInsight.service_name == service_name)
        count_stmt = count_stmt.where(AIInsight.service_name == service_name)
    if anomaly_only:
        base_stmt = base_stmt.where(AIInsight.anomaly_detected.is_(True))
        count_stmt = count_stmt.where(AIInsight.anomaly_detected.is_(True))

    total = int((await session.execute(count_stmt)).scalar_one() or 0)
    rows = (
        await session.execute(base_stmt.order_by(desc(AIInsight.created_at), desc(AIInsight.id)).limit(limit))
    ).scalars().all()

    return AIInsightsListResponse(
        items=[AIInsightOut.model_validate(r) for r in rows],
        total=total,
    )
