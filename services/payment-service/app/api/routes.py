"""REST API endpoints for synthetic payments and scenario simulation."""

from datetime import datetime, timezone
from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.models.payment import (
    PaymentListResponse,
    PaymentScenario,
    PaymentStatisticsResponse,
    PaymentTransaction,
    PaymentTransactionOut,
    ScenarioActivateRequest,
    ScenarioActivationResponse,
    SimulatorStartRequest,
    SimulatorStatusResponse,
    TransactionStatus,
)
from app.scenarios.definitions import SCENARIO_PROFILES
from app.simulator.engine import PaymentSimulator

router = APIRouter(prefix="/api/v1", tags=["payments", "simulator"])


def get_simulator(request: Request) -> PaymentSimulator:
    """Retrieve the active PaymentSimulator from application state."""
    return request.app.state.simulator


@router.get("/payments", response_model=PaymentListResponse)
async def list_payments(
    status: TransactionStatus | None = Query(default=None),
    scenario: PaymentScenario | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db_session),
) -> PaymentListResponse:
    """Return paginated synthetic payment transactions."""
    base_stmt = select(PaymentTransaction)
    count_stmt = select(func.count(PaymentTransaction.id))

    if status is not None:
        base_stmt = base_stmt.where(PaymentTransaction.status == status.value)
        count_stmt = count_stmt.where(PaymentTransaction.status == status.value)
    if scenario is not None:
        base_stmt = base_stmt.where(PaymentTransaction.scenario == scenario.value)
        count_stmt = count_stmt.where(PaymentTransaction.scenario == scenario.value)

    total = int((await session.execute(count_stmt)).scalar_one() or 0)
    rows = (
        await session.execute(
            base_stmt.order_by(desc(PaymentTransaction.created_at), desc(PaymentTransaction.id))
            .offset(offset)
            .limit(limit)
        )
    ).scalars().all()

    return PaymentListResponse(
        items=[PaymentTransactionOut.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/payments/statistics", response_model=PaymentStatisticsResponse)
async def get_payment_statistics(
    window_minutes: int | None = Query(default=None, ge=1, le=10080),
    session: AsyncSession = Depends(get_db_session),
    simulator: PaymentSimulator = Depends(get_simulator),
) -> PaymentStatisticsResponse:
    """Return aggregated synthetic payment statistics including P95 latency."""
    return await simulator.get_statistics(session=session, window_minutes=window_minutes)


@router.post("/simulator/start", response_model=SimulatorStatusResponse)
async def start_simulator(
    body: SimulatorStartRequest | None = Body(default=None),
    simulator: PaymentSimulator = Depends(get_simulator),
) -> SimulatorStatusResponse:
    """Start the deterministic synthetic transaction stream."""
    req = body or SimulatorStartRequest()
    return await simulator.start(rps=req.rps, seed=req.seed, scenario=req.scenario)


@router.post("/simulator/stop", response_model=SimulatorStatusResponse)
async def stop_simulator(
    simulator: PaymentSimulator = Depends(get_simulator),
) -> SimulatorStatusResponse:
    """Stop the synthetic transaction stream."""
    return await simulator.stop()


@router.post("/simulator/scenarios/{scenario}", response_model=ScenarioActivationResponse)
async def activate_scenario(
    scenario: PaymentScenario,
    request: Request,
    body: ScenarioActivateRequest | None = Body(default=None),
    simulator: PaymentSimulator = Depends(get_simulator),
) -> ScenarioActivationResponse:
    """Activate a deterministic payment scenario and emit synthetic telemetry."""
    req = body or ScenarioActivateRequest()
    corr_id = getattr(request.state, "correlation_id", None)
    previous, generated_count, emitted_count, used_corr_id = await simulator.activate_scenario(
        scenario=scenario,
        seed=req.seed,
        immediate_batch=req.immediate_batch,
        correlation_id=corr_id,
    )
    profile = SCENARIO_PROFILES[scenario]
    return ScenarioActivationResponse(
        previous_scenario=previous,
        active_scenario=scenario,
        description=profile.description,
        immediate_transactions_generated=generated_count,
        telemetry_events_emitted=emitted_count,
        correlation_id=used_corr_id,
        activated_at=datetime.now(timezone.utc),
        status=simulator.get_status(),
    )


@router.get("/simulator/status", response_model=SimulatorStatusResponse)
async def get_simulator_status(
    simulator: PaymentSimulator = Depends(get_simulator),
) -> SimulatorStatusResponse:
    """Return current simulator status and active scenario."""
    return simulator.get_status()
