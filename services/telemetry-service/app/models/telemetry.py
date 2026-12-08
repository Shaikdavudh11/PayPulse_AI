"""ORM and Pydantic models for Telemetry Service."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, Float, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class TelemetryCategory(str, Enum):
    PAYMENT = "payment"
    APPLICATION_LOG = "application_log"
    SERVICE_METRIC = "service_metric"
    INFRA_METRIC = "infra_metric"
    DEPLOYMENT = "deployment"
    TRACE = "trace"


class TelemetrySeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class TelemetryEvent(Base):
    """Normalized telemetry event persisted in the `telemetry` schema."""

    __tablename__ = "telemetry_events"
    __table_args__ = (
        Index("ix_telemetry_events_timestamp", "timestamp"),
        Index("ix_telemetry_events_service", "service_name"),
        Index("ix_telemetry_events_category", "category"),
        Index("ix_telemetry_events_severity", "severity"),
        Index("ix_telemetry_events_corr", "correlation_id"),
        {"schema": "telemetry"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    service_name: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO")
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    tags: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class TelemetryMetric(Base):
    """Time-series aggregated service and infrastructure metrics."""

    __tablename__ = "telemetry_metrics"
    __table_args__ = (
        Index("ix_telemetry_metrics_timestamp", "timestamp"),
        Index("ix_telemetry_metrics_service", "service_name"),
        {"schema": "telemetry"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_name: Mapped[str] = mapped_column(String(64), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    scenario: Mapped[str | None] = mapped_column(String(32), nullable=True)
    failure_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    p95_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    timeout_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    error_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    db_connection_utilization: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cpu_utilization: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    memory_utilization: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    availability: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    transaction_volume: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tags: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class TelemetryEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: str
    event_type: str
    service_name: str
    category: str
    severity: str
    message: str | None = None
    correlation_id: str
    payload: dict[str, Any]
    tags: dict[str, Any]
    timestamp: datetime


class TelemetryEventListResponse(BaseModel):
    items: list[TelemetryEventOut]
    total: int
    limit: int
    offset: int


class TelemetryMetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    service_name: str
    correlation_id: str
    scenario: str | None = None
    failure_rate: float
    avg_latency_ms: float
    p95_latency_ms: float
    timeout_rate: float
    error_rate: float
    db_connection_utilization: float
    cpu_utilization: float
    memory_utilization: float
    availability: float
    transaction_volume: int
    tags: dict[str, Any]
    timestamp: datetime


class TelemetryMetricListResponse(BaseModel):
    items: list[TelemetryMetricOut]
    total: int
    aggregated_summary: dict[str, Any] = Field(default_factory=dict)


class ServiceHealthItem(BaseModel):
    service_name: str
    status: str  # HEALTHY | DEGRADED | CRITICAL
    availability: float
    failure_rate: float
    avg_latency_ms: float
    p95_latency_ms: float
    db_connection_utilization: float
    cpu_utilization: float
    memory_utilization: float
    last_seen: datetime
    active_scenario: str | None = None


class ServiceHealthListResponse(BaseModel):
    services: list[ServiceHealthItem]
    total_services: int
    generated_at: datetime


class HealthStatusResponse(BaseModel):
    status: str
    service: str
    version: str
    timestamp: datetime
    checks: dict[str, Any] = Field(default_factory=dict)
