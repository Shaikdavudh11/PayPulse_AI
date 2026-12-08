"""Deterministic synthetic payment simulator engine."""

import asyncio
from datetime import datetime, timedelta, timezone
import logging
import random
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.events import PaymentEventPublisher
from app.metrics import (
    PAYMENT_TRANSACTION_LATENCY_MS,
    PAYMENT_TRANSACTIONS_TOTAL,
    SIMULATOR_ACTIVE_SCENARIO,
)
from app.models.payment import (
    PaymentScenario,
    PaymentStatisticsResponse,
    PaymentTransaction,
    SimulatorStatusResponse,
    TransactionStatus,
)
from app.scenarios.definitions import SCENARIO_PROFILES

logger = logging.getLogger("payment-service.simulator")

CURRENCIES = ("INR", "INR", "INR", "USD", "EUR")
PAYMENT_METHODS = (
    "SYNTHETIC_UPI",
    "SYNTHETIC_UPI",
    "SYNTHETIC_CARD",
    "SYNTHETIC_NETBANKING",
    "SYNTHETIC_WALLET",
)
MERCHANT_CATEGORIES = (
    "E-Commerce",
    "Bill Payments",
    "Digital Retail",
    "Travel & Transit",
    "Subscription SaaS",
)


class PaymentSimulator:
    """Seeded, deterministic synthetic payment generator and scenario controller."""

    def __init__(
        self,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
        publisher: PaymentEventPublisher,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._publisher = publisher

        self._seed = settings.payment_simulator_seed
        self._rng = random.Random(self._seed)
        self._active_scenario = PaymentScenario.NORMAL
        self._rps = settings.simulator_default_rps
        self._running = False
        self._task: asyncio.Task | None = None
        self._seq = 0
        self._total_generated = 0
        self._last_batch_generated = 0
        self._started_at: datetime | None = None
        self._last_tick_at: datetime | None = None
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Synchronize sequence counter from database to ensure unique transaction refs."""
        async with self._session_factory() as session:
            result = await session.execute(select(func.coalesce(func.max(PaymentTransaction.id), 0)))
            max_id = result.scalar_one() or 0
            self._seq = int(max_id)
        self._update_scenario_gauge()

    def _update_scenario_gauge(self) -> None:
        for scenario in PaymentScenario:
            SIMULATOR_ACTIVE_SCENARIO.labels(scenario=scenario.value).set(
                1.0 if scenario == self._active_scenario else 0.0
            )

    def _pick_status(self, weights: dict[TransactionStatus, float]) -> TransactionStatus:
        roll = self._rng.random()
        cumulative = 0.0
        for status, weight in weights.items():
            cumulative += weight
            if roll <= cumulative:
                return status
        return TransactionStatus.SUCCESS

    def _build_synthetic_transaction(self, correlation_id: str) -> PaymentTransaction:
        profile = SCENARIO_PROFILES[self._active_scenario]
        self._seq += 1

        status = self._pick_status(profile.status_weights)
        if self._rng.random() < profile.spike_probability:
            latency = round(self._rng.uniform(profile.spike_latency_min_ms, profile.spike_latency_max_ms), 2)
        else:
            latency = round(self._rng.uniform(profile.latency_min_ms, profile.latency_max_ms), 2)

        error_code: str | None = None
        if status in (TransactionStatus.FAILED, TransactionStatus.TIMEOUT):
            error_code = self._rng.choice(profile.error_codes)

        txn_ref = f"TXN-{self._seed:03d}-{self._seq:08d}"
        amount = round(self._rng.uniform(50.0, 25000.0), 2)
        currency = self._rng.choice(CURRENCIES)
        method = self._rng.choice(PAYMENT_METHODS)
        merchant = self._rng.choice(MERCHANT_CATEGORIES)

        return PaymentTransaction(
            transaction_ref=txn_ref,
            amount=amount,
            currency=currency,
            payment_method=method,
            status=status.value,
            error_code=error_code,
            latency_ms=latency,
            scenario=self._active_scenario.value,
            merchant_category=merchant,
            upstream_dependency=profile.upstream_dependency,
            correlation_id=correlation_id,
            created_at=datetime.now(timezone.utc),
        )

    async def generate_batch(self, count: int, correlation_id: str | None = None) -> tuple[list[PaymentTransaction], int]:
        """Deterministically generate and persist `count` synthetic transactions."""
        if count <= 0:
            return [], 0

        corr_id = correlation_id or f"sim-{uuid.uuid4().hex[:12]}"
        async with self._lock:
            txns = [self._build_synthetic_transaction(corr_id) for _ in range(count)]
            async with self._session_factory() as session:
                session.add_all(txns)
                await session.commit()
                for txn in txns:
                    await session.refresh(txn)

            for txn in txns:
                PAYMENT_TRANSACTIONS_TOTAL.labels(
                    status=txn.status,
                    scenario=txn.scenario,
                    payment_method=txn.payment_method,
                ).inc()
                PAYMENT_TRANSACTION_LATENCY_MS.labels(scenario=txn.scenario).observe(txn.latency_ms)

            self._total_generated += len(txns)
            self._last_batch_generated = len(txns)
            self._last_tick_at = datetime.now(timezone.utc)

        emitted = await self._publisher.publish_batch(txns, self._active_scenario, corr_id)
        return txns, emitted

    async def _run_loop(self) -> None:
        logger.info("Payment simulator background loop started (rps=%.2f)", self._rps)
        while self._running:
            try:
                batch_size = max(1, int(round(self._rps * self._settings.simulator_tick_interval_seconds)))
                await self.generate_batch(batch_size)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("Error inside payment simulator loop: %s", exc)
            await asyncio.sleep(self._settings.simulator_tick_interval_seconds)

    async def start(
        self,
        rps: float | None = None,
        seed: int | None = None,
        scenario: PaymentScenario | None = None,
    ) -> SimulatorStatusResponse:
        """Start the synthetic payment background generator."""
        if rps is not None:
            self._rps = rps
        if seed is not None:
            self._seed = seed
            self._rng = random.Random(self._seed)
        if scenario is not None:
            self._active_scenario = scenario
            self._update_scenario_gauge()

        if not self._running:
            self._running = True
            self._started_at = datetime.now(timezone.utc)
            self._task = asyncio.create_task(self._run_loop())

        return self.get_status()

    async def stop(self) -> SimulatorStatusResponse:
        """Stop the synthetic payment background generator."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        return self.get_status()

    async def activate_scenario(
        self,
        scenario: PaymentScenario,
        seed: int | None = None,
        immediate_batch: int = 20,
        correlation_id: str | None = None,
    ) -> tuple[PaymentScenario, int, int, str]:
        """Switch active demo scenario deterministically and emit an immediate batch."""
        previous = self._active_scenario
        if seed is not None:
            self._seed = seed
            self._rng = random.Random(self._seed)
        self._active_scenario = scenario
        self._update_scenario_gauge()

        corr_id = correlation_id or f"scen-{uuid.uuid4().hex[:12]}"
        txns, emitted = await self.generate_batch(immediate_batch, correlation_id=corr_id)
        return previous, len(txns), emitted, corr_id

    def get_status(self) -> SimulatorStatusResponse:
        """Return current simulator status."""
        return SimulatorStatusResponse(
            running=self._running,
            active_scenario=self._active_scenario,
            seed=self._seed,
            rps=self._rps,
            total_generated=self._total_generated,
            last_batch_generated=self._last_batch_generated,
            started_at=self._started_at,
            last_tick_at=self._last_tick_at,
        )

    async def get_statistics(
        self,
        session: AsyncSession,
        window_minutes: int | None = None,
    ) -> PaymentStatisticsResponse:
        """Compute live transaction statistics and P95 latency from stored transactions."""
        stmt = select(PaymentTransaction)
        if window_minutes is not None and window_minutes > 0:
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
            stmt = stmt.where(PaymentTransaction.created_at >= cutoff)

        result = await session.execute(stmt)
        rows = list(result.scalars().all())

        total = len(rows)
        status_breakdown = {s.value: 0 for s in TransactionStatus}
        error_breakdown: dict[str, int] = {}
        latencies: list[float] = []

        for row in rows:
            status_breakdown[row.status] = status_breakdown.get(row.status, 0) + 1
            latencies.append(row.latency_ms)
            if row.error_code:
                error_breakdown[row.error_code] = error_breakdown.get(row.error_code, 0) + 1

        success_count = status_breakdown[TransactionStatus.SUCCESS.value]
        failed_count = status_breakdown[TransactionStatus.FAILED.value]
        pending_count = status_breakdown[TransactionStatus.PENDING.value]
        timeout_count = status_breakdown[TransactionStatus.TIMEOUT.value]

        if total == 0:
            success_rate = 100.0
            failure_rate = 0.0
            timeout_rate = 0.0
            avg_latency = 0.0
            p95_latency = 0.0
        else:
            success_rate = round((success_count / total) * 100.0, 2)
            failure_rate = round(((failed_count + timeout_count) / total) * 100.0, 2)
            timeout_rate = round((timeout_count / total) * 100.0, 2)
            latencies.sort()
            p95_idx = min(len(latencies) - 1, int(0.95 * (len(latencies) - 1)))
            avg_latency = round(sum(latencies) / total, 2)
            p95_latency = round(latencies[p95_idx], 2)

        return PaymentStatisticsResponse(
            total_transactions=total,
            successful_transactions=success_count,
            failed_transactions=failed_count,
            pending_transactions=pending_count,
            timeout_transactions=timeout_count,
            success_rate=success_rate,
            failure_rate=failure_rate,
            timeout_rate=timeout_rate,
            avg_latency_ms=avg_latency,
            p95_latency_ms=p95_latency,
            active_scenario=self._active_scenario,
            status_breakdown=status_breakdown,
            error_breakdown=error_breakdown,
            window_minutes=window_minutes,
            generated_at=datetime.now(timezone.utc),
        )
