"""ORM and Pydantic models for AI Engine anomaly detection, RCA, and insights."""

from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Boolean, DateTime, Float, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AIInsight(Base):
    """Persisted AI anomaly & RCA analysis insight in the `ai_engine` schema."""

    __tablename__ = "ai_insights"
    __table_args__ = (
        Index("ix_ai_insights_created_at", "created_at"),
        Index("ix_ai_insights_service", "service_name"),
        Index("ix_ai_insights_corr", "correlation_id"),
        {"schema": "ai_engine"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    analysis_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    service_name: Mapped[str] = mapped_column(String(64), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    anomaly_detected: Mapped[bool] = mapped_column(Boolean, nullable=False)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    analysis_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    probable_root_cause: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    rca_output: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    anomaly_details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class TelemetryObservation(BaseModel):
    """8-dimensional telemetry observation analyzed by Anomaly Detection."""

    failure_rate: float = Field(default=0.01, ge=0.0, le=1.0)
    transaction_volume: int = Field(default=20, ge=0)
    avg_latency_ms: float = Field(default=55.0, ge=0.0)
    p95_latency_ms: float = Field(default=110.0, ge=0.0)
    timeout_rate: float = Field(default=0.002, ge=0.0, le=1.0)
    error_rate: float = Field(default=0.01, ge=0.0, le=1.0)
    availability: float = Field(default=1.0, ge=0.0, le=1.0)
    db_connection_utilization: float = Field(default=0.32, ge=0.0, le=1.0)
    cpu_utilization: float = Field(default=0.30, ge=0.0, le=1.0)
    memory_utilization: float = Field(default=0.40, ge=0.0, le=1.0)


class AnomalyDetectRequest(BaseModel):
    service_name: str = "payment-service"
    correlation_id: str | None = None
    current_observation: TelemetryObservation
    baseline_observations: list[TelemetryObservation] = Field(default_factory=list)


class MetricDeviation(BaseModel):
    metric: str
    current_value: float
    baseline_mean: float
    baseline_std: float
    z_score: float
    is_anomalous: bool


class AnomalyDetectResponse(BaseModel):
    service_name: str
    anomaly_detected: bool
    anomaly_score: float = Field(ge=0.0, le=1.0)
    ml_isolation_score: float
    max_z_score: float
    severity: str
    breached_metrics: list[str]
    deviations: list[MetricDeviation]
    baseline_sample_count: int
    evaluated_at: datetime


class CorrelatedContext(BaseModel):
    service_name: str
    correlation_id: str
    dependent_services: list[str]
    error_codes: list[str]
    correlated_events_count: int
    deployment_events_detected: bool
    evidence_signals: list[str]


class AIRCAOutput(BaseModel):
    """Exact validated JSON contract required by Section 7.E and shared/schemas/ai-rca-output.schema.json."""

    incident_summary: str = Field(min_length=1)
    probable_root_cause: str = Field(min_length=1)
    supporting_evidence: list[str] = Field(min_length=1)
    alternative_causes: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=100.0)
    severity: str = Field(pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    affected_services: list[str] = Field(min_length=1)
    recommended_actions: list[str] = Field(min_length=1)
    business_impact: str = Field(min_length=1)


class AnalyzeRequest(BaseModel):
    service_name: str = "payment-service"
    correlation_id: str | None = None
    scenario: str | None = None
    current_observation: TelemetryObservation
    baseline_observations: list[TelemetryObservation] = Field(default_factory=list)
    logs: list[str] = Field(default_factory=list)
    error_codes: list[str] = Field(default_factory=list)
    deployment_recent: bool = False


class RootCauseRequest(BaseModel):
    service_name: str = "payment-service"
    correlation_id: str | None = None
    observation: TelemetryObservation
    anomaly_result: AnomalyDetectResponse | None = None
    logs: list[str] = Field(default_factory=list)
    error_codes: list[str] = Field(default_factory=list)
    deployment_recent: bool = False


class RecommendationsRequest(BaseModel):
    probable_root_cause: str
    service_name: str = "payment-service"
    observation: TelemetryObservation | None = None
    error_codes: list[str] = Field(default_factory=list)


class RecommendationsResponse(BaseModel):
    runbook_id: str
    runbook_title: str
    cause_key: str
    recommended_actions: list[str]
    simulated_remediation_action: str


class AnalyzeResponse(BaseModel):
    analysis_id: str
    service_name: str
    correlation_id: str
    anomaly: AnomalyDetectResponse
    correlation: CorrelatedContext
    rca: AIRCAOutput
    analysis_mode: str
    simulated_remediation_action: str
    incident_created: bool = False
    created_at: datetime


class AIInsightOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    analysis_id: str
    service_name: str
    correlation_id: str
    anomaly_detected: bool
    anomaly_score: float
    severity: str
    analysis_mode: str
    probable_root_cause: str
    confidence: float
    rca_output: dict[str, Any]
    anomaly_details: dict[str, Any]
    created_at: datetime


class AIInsightsListResponse(BaseModel):
    items: list[AIInsightOut]
    total: int


class HealthStatusResponse(BaseModel):
    status: str
    service: str
    version: str
    timestamp: datetime
    checks: dict[str, Any] = Field(default_factory=dict)
