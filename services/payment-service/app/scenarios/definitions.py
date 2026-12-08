"""Deterministic scenario definitions for synthetic payment simulation."""

from dataclasses import dataclass
from app.models.payment import PaymentScenario, TransactionStatus


@dataclass(frozen=True)
class ScenarioProfile:
    """Probabilistic & telemetry profile for a deterministic demo scenario."""

    name: PaymentScenario
    description: str
    # Cumulative probabilities must sum to 1.0
    status_weights: dict[TransactionStatus, float]
    latency_min_ms: float
    latency_max_ms: float
    spike_latency_min_ms: float
    spike_latency_max_ms: float
    spike_probability: float
    error_codes: tuple[str, ...]
    upstream_dependency: str | None
    # Correlated synthetic infra signals emitted alongside payment telemetry
    db_connection_utilization: float
    cpu_utilization: float
    memory_utilization: float
    service_availability: float
    severity: str


SCENARIO_PROFILES: dict[PaymentScenario, ScenarioProfile] = {
    PaymentScenario.NORMAL: ScenarioProfile(
        name=PaymentScenario.NORMAL,
        description="Healthy baseline synthetic payment traffic with low latency and ~98.5% success rate.",
        status_weights={
            TransactionStatus.SUCCESS: 0.985,
            TransactionStatus.FAILED: 0.008,
            TransactionStatus.PENDING: 0.005,
            TransactionStatus.TIMEOUT: 0.002,
        },
        latency_min_ms=28.0,
        latency_max_ms=92.0,
        spike_latency_min_ms=110.0,
        spike_latency_max_ms=180.0,
        spike_probability=0.05,
        error_codes=("INSUFFICIENT_SYNTHETIC_FUNDS", "VALIDATION_REJECTED"),
        upstream_dependency="synthetic-clearing-switch",
        db_connection_utilization=0.32,
        cpu_utilization=0.28,
        memory_utilization=0.41,
        service_availability=1.0,
        severity="INFO",
    ),
    PaymentScenario.FAILURE_SPIKE: ScenarioProfile(
        name=PaymentScenario.FAILURE_SPIKE,
        description="Database connection pool saturation causing payment failure spike (~18-24% failures/timeouts) and elevated query latency.",
        status_weights={
            TransactionStatus.SUCCESS: 0.76,
            TransactionStatus.FAILED: 0.14,
            TransactionStatus.PENDING: 0.02,
            TransactionStatus.TIMEOUT: 0.08,
        },
        latency_min_ms=180.0,
        latency_max_ms=520.0,
        spike_latency_min_ms=850.0,
        spike_latency_max_ms=2100.0,
        spike_probability=0.35,
        error_codes=("DB_POOL_EXHAUSTED", "PAYMENT_GATEWAY_TIMEOUT", "TXN_LOCK_WAIT_EXCEEDED"),
        upstream_dependency="synthetic-ledger-db",
        db_connection_utilization=0.95,
        cpu_utilization=0.81,
        memory_utilization=0.78,
        service_availability=0.92,
        severity="CRITICAL",
    ),
    PaymentScenario.HIGH_LATENCY: ScenarioProfile(
        name=PaymentScenario.HIGH_LATENCY,
        description="Elevated tail latency (800ms-2400ms P95) due to downstream network congestion and retry amplification.",
        status_weights={
            TransactionStatus.SUCCESS: 0.89,
            TransactionStatus.FAILED: 0.03,
            TransactionStatus.PENDING: 0.03,
            TransactionStatus.TIMEOUT: 0.05,
        },
        latency_min_ms=420.0,
        latency_max_ms=1150.0,
        spike_latency_min_ms=1400.0,
        spike_latency_max_ms=2800.0,
        spike_probability=0.40,
        error_codes=("DOWNSTREAM_SLOW_RESPONSE", "GATEWAY_READ_TIMEOUT"),
        upstream_dependency="synthetic-fraud-scorer",
        db_connection_utilization=0.58,
        cpu_utilization=0.62,
        memory_utilization=0.55,
        service_availability=0.98,
        severity="WARNING",
    ),
    PaymentScenario.SERVICE_OUTAGE: ScenarioProfile(
        name=PaymentScenario.SERVICE_OUTAGE,
        description="Severe synthetic payment processor outage with ~90% transaction failures and degraded availability.",
        status_weights={
            TransactionStatus.SUCCESS: 0.08,
            TransactionStatus.FAILED: 0.68,
            TransactionStatus.PENDING: 0.04,
            TransactionStatus.TIMEOUT: 0.20,
        },
        latency_min_ms=650.0,
        latency_max_ms=1900.0,
        spike_latency_min_ms=2200.0,
        spike_latency_max_ms=4500.0,
        spike_probability=0.55,
        error_codes=("PROCESSOR_UNAVAILABLE", "CIRCUIT_BREAKER_OPEN", "WORKER_CRASH_502"),
        upstream_dependency="synthetic-core-processor",
        db_connection_utilization=0.88,
        cpu_utilization=0.94,
        memory_utilization=0.91,
        service_availability=0.35,
        severity="CRITICAL",
    ),
    PaymentScenario.UPSTREAM_FAILURE: ScenarioProfile(
        name=PaymentScenario.UPSTREAM_FAILURE,
        description="Upstream clearing switch returning HTTP 503/timeouts across synthetic UPI and card rails.",
        status_weights={
            TransactionStatus.SUCCESS: 0.54,
            TransactionStatus.FAILED: 0.26,
            TransactionStatus.PENDING: 0.04,
            TransactionStatus.TIMEOUT: 0.16,
        },
        latency_min_ms=300.0,
        latency_max_ms=950.0,
        spike_latency_min_ms=1500.0,
        spike_latency_max_ms=3200.0,
        spike_probability=0.45,
        error_codes=("UPSTREAM_503_UNAVAILABLE", "UPSTREAM_SWITCH_TIMEOUT", "CLEARING_PARTNER_ERROR"),
        upstream_dependency="synthetic-clearing-switch",
        db_connection_utilization=0.46,
        cpu_utilization=0.52,
        memory_utilization=0.49,
        service_availability=0.76,
        severity="CRITICAL",
    ),
}
