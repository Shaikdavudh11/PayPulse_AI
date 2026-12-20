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


def _get_deployment_state(request: Request) -> dict:
    if not hasattr(request.app.state, "deployment_state"):
        request.app.state.deployment_state = {
            "active_version": "v2.4.0",
            "previous_version": None,
            "history": [
                {
                    "version": "v2.4.0",
                    "commit_sha": "a1b2c3d",
                    "action": "deploy",
                    "scenario": "normal",
                    "status": "HEALTHY",
                    "notes": "Baseline stable production release",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            ],
        }
    return request.app.state.deployment_state


@router.get("/simulator/deployments")
async def list_deployments(request: Request) -> dict:
    """Return active version and deployment/rollback history."""
    return _get_deployment_state(request)


@router.post("/simulator/deploy")
async def simulate_deployment(
    request: Request,
    body: dict = Body(default={}),
    simulator: PaymentSimulator = Depends(get_simulator),
) -> dict:
    """Simulate a new release rollout (optionally introducing a failure/latency regression)."""
    state = _get_deployment_state(request)
    version = str(body.get("version") or "v2.4.1")
    commit_sha = str(body.get("commit_sha") or "f9e8d7c")
    scenario_name = str(body.get("scenario") or "failure_spike")
    notes = str(body.get("notes") or "Simulated canary release with DB pool timeout regression")
    scenario = PaymentScenario(scenario_name)

    state["previous_version"] = state["active_version"]
    state["active_version"] = version

    corr_id = getattr(request.state, "correlation_id", f"dep-{version}")
    await simulator.activate_scenario(
        scenario=scenario,
        seed=42,
        immediate_batch=20,
        correlation_id=corr_id,
    )

    entry = {
        "version": version,
        "commit_sha": commit_sha,
        "action": "deploy",
        "scenario": scenario.value,
        "status": "DEGRADED" if scenario != PaymentScenario.NORMAL else "HEALTHY",
        "notes": notes,
        "correlation_id": corr_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    state["history"].insert(0, entry)

    # Best-effort emit deployment telemetry event
    publisher = getattr(request.app.state, "publisher", None)
    if publisher is not None:
        await publisher._post_telemetry_with_retry(
            "/api/v1/telemetry/events",
            {
                "event_type": "deployment.release.completed",
                "source_service": "payment-service",
                "correlation_id": corr_id,
                "category": "deployment",
                "severity": "WARNING" if scenario != PaymentScenario.NORMAL else "INFO",
                "message": f"Deployed payment-service {version} ({commit_sha}): {notes}",
                "payload": entry,
            },
            corr_id,
        )

    return {
        "active_version": state["active_version"],
        "previous_version": state["previous_version"],
        "deployment": entry,
        "history": state["history"][:20],
    }


@router.post("/simulator/rollback")
async def simulate_rollback(
    request: Request,
    simulator: PaymentSimulator = Depends(get_simulator),
) -> dict:
    """Roll back payment-service to its previous stable version and restore normal scenario."""
    state = _get_deployment_state(request)
    rolled_back_from = state["active_version"]
    target_version = state["previous_version"] or "v2.4.0"

    state["active_version"] = target_version
    state["previous_version"] = rolled_back_from

    corr_id = getattr(request.state, "correlation_id", f"rb-{target_version}")
    await simulator.activate_scenario(
        scenario=PaymentScenario.NORMAL,
        seed=42,
        immediate_batch=20,
        correlation_id=corr_id,
    )

    entry = {
        "version": target_version,
        "commit_sha": "a1b2c3d",
        "action": "rollback",
        "scenario": "normal",
        "status": "HEALTHY",
        "notes": f"Rolled back from {rolled_back_from} to {target_version}; normal traffic restored.",
        "correlation_id": corr_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    state["history"].insert(0, entry)

    publisher = getattr(request.app.state, "publisher", None)
    if publisher is not None:
        await publisher._post_telemetry_with_retry(
            "/api/v1/telemetry/events",
            {
                "event_type": "deployment.rollback.completed",
                "source_service": "payment-service",
                "correlation_id": corr_id,
                "category": "deployment",
                "severity": "INFO",
                "message": entry["notes"],
                "payload": entry,
            },
            corr_id,
        )

    return {
        "active_version": state["active_version"],
        "rolled_back_from": rolled_back_from,
        "deployment": entry,
        "history": state["history"][:20],
    }
