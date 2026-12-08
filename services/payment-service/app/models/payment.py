"""ORM and Pydantic models for synthetic payment transactions and simulator state."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from sqlalchemy import DateTime, Float, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from pydantic import BaseModel, ConfigDict, Field

from app.db import Base


class TransactionStatus(str, Enum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    PENDING = "PENDING"
    TIMEOUT = "TIMEOUT"


class PaymentScenario(str, Enum):
    NORMAL = "normal"
    FAILURE_SPIKE = "failure_spike"
    HIGH_LATENCY = "high_latency"
    SERVICE_OUTAGE = "service_outage"
    UPSTREAM_FAILURE = "upstream_failure"


class PaymentTransaction(Base):
    """Synthetic payment transaction persisted in the `payments` schema."""

    __tablename__ = "payment_transactions"
    __table_args__ = (
        Index("ix_payments_created_at", "created_at"),
        Index("ix_payments_status", "status"),
        Index("ix_payments_scenario", "scenario"),
        {"schema": "payments"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_ref: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    scenario: Mapped[str] = mapped_column(String(32), nullable=False)
    merchant_category: Mapped[str] = mapped_column(String(64), nullable=False)
    upstream_dependency: Mapped[str | None] = mapped_column(String(64), nullable=True)
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class PaymentTransactionOut(BaseModel):
    """API representation of a synthetic payment transaction."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_ref: str
    amount: float
    currency: str
    payment_method: str
    status: TransactionStatus
    error_code: str | None = None
    latency_ms: float
    scenario: PaymentScenario
    merchant_category: str
    upstream_dependency: str | None = None
    correlation_id: str
    created_at: datetime


class PaymentListResponse(BaseModel):
    """Paginated payment transactions response."""

    items: list[PaymentTransactionOut]
    total: int
    limit: int
    offset: int


class PaymentStatisticsResponse(BaseModel):
    """Aggregated payment statistics for dashboards and AI baselines."""

    total_transactions: int
    successful_transactions: int
    failed_transactions: int
    pending_transactions: int
    timeout_transactions: int
    success_rate: float
    failure_rate: float
    timeout_rate: float
    avg_latency_ms: float
    p95_latency_ms: float
    active_scenario: PaymentScenario
    status_breakdown: dict[str, int]
    error_breakdown: dict[str, int]
    window_minutes: int | None = None
    generated_at: datetime


class SimulatorStartRequest(BaseModel):
    """Optional parameters when starting the payment simulator."""

    rps: float = Field(default=2.0, ge=0.5, le=50.0)
    seed: int | None = Field(default=None, ge=1)
    scenario: PaymentScenario | None = None


class ScenarioActivateRequest(BaseModel):
    """Optional parameters when activating a scenario."""

    seed: int | None = Field(default=None, ge=1)
    immediate_batch: int = Field(default=20, ge=0, le=200)


class SimulatorStatusResponse(BaseModel):
    """Live simulator status."""

    running: bool
    active_scenario: PaymentScenario
    seed: int
    rps: float
    total_generated: int
    last_batch_generated: int
    started_at: datetime | None = None
    last_tick_at: datetime | None = None


class ScenarioActivationResponse(BaseModel):
    """Response returned after switching simulator scenario."""

    previous_scenario: PaymentScenario
    active_scenario: PaymentScenario
    description: str
    immediate_transactions_generated: int
    telemetry_events_emitted: int
    correlation_id: str
    activated_at: datetime
    status: SimulatorStatusResponse


class HealthStatusResponse(BaseModel):
    """Standard health/readiness response."""

    status: str
    service: str
    version: str
    timestamp: datetime
    checks: dict[str, Any] = Field(default_factory=dict)
