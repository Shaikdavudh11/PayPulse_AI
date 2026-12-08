"""ORM and Pydantic models for Incident Management Service."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, Float, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class IncidentSeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class IncidentStatus(str, Enum):
    DETECTED = "DETECTED"
    INVESTIGATING = "INVESTIGATING"
    IDENTIFIED = "IDENTIFIED"
    REMEDIATION_PENDING = "REMEDIATION_PENDING"
    RESOLVED = "RESOLVED"


class Incident(Base):
    """Incident record persisted in the `incidents` PostgreSQL schema."""

    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_status", "status"),
        Index("ix_incidents_severity", "severity"),
        Index("ix_incidents_detected_at", "detected_at"),
        Index("ix_incidents_idem", "idempotency_key"),
        {"schema": "incidents"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=IncidentStatus.DETECTED.value)
    affected_services: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    probable_root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_evidence: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    ai_recommendations: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    business_impact: Mapped[str | None] = mapped_column(Text, nullable=True)
    simulated_remediation_action: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ai_analysis_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False)

    approved_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    approval_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    remediation_details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    timeline: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)

    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IncidentCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=256)
    severity: IncidentSeverity = IncidentSeverity.HIGH
    affected_services: list[str] = Field(default_factory=lambda: ["payment-service"], min_length=1)
    probable_root_cause: str | None = None
    supporting_evidence: list[str] = Field(default_factory=list)
    ai_recommendations: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=100.0)
    business_impact: str | None = None
    simulated_remediation_action: str | None = "restore_normal_baseline"
    correlation_id: str | None = None
    idempotency_key: str | None = None
    ai_analysis_id: str | None = None


class IncidentUpdateRequest(BaseModel):
    status: IncidentStatus | None = None
    severity: IncidentSeverity | None = None
    probable_root_cause: str | None = None
    resolution_notes: str | None = None
    additional_evidence: list[str] = Field(default_factory=list)


class IncidentApproveRequest(BaseModel):
    approved_by: str = Field(min_length=2, max_length=128)
    comment: str | None = Field(default="Approved safe simulated remediation via PayPulse AI.")


class IncidentRemediateRequest(BaseModel):
    executed_by: str = Field(default="sre-operator", min_length=2, max_length=128)
    notes: str | None = None


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: str
    idempotency_key: str | None = None
    title: str
    severity: IncidentSeverity
    status: IncidentStatus
    affected_services: list[str]
    probable_root_cause: str | None = None
    supporting_evidence: list[str]
    ai_recommendations: list[str]
    confidence: float | None = None
    business_impact: str | None = None
    simulated_remediation_action: str | None = None
    ai_analysis_id: str | None = None
    correlation_id: str
    approved_by: str | None = None
    approval_comment: str | None = None
    approved_at: datetime | None = None
    remediation_details: dict[str, Any] | None = None
    resolution_notes: str | None = None
    timeline: list[dict[str, Any]]
    detected_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


class IncidentListResponse(BaseModel):
    items: list[IncidentOut]
    total: int
    active_count: int
    critical_count: int


class IncidentReportResponse(BaseModel):
    incident_id: str
    title: str
    severity: str
    status: str
    detected_at: datetime
    resolved_at: datetime | None = None
    mttr_seconds: float | None = None
    affected_services: list[str]
    probable_root_cause: str | None = None
    confidence: float | None = None
    supporting_evidence: list[str]
    ai_recommendations: list[str]
    approval_audit: dict[str, Any]
    remediation_summary: dict[str, Any] | None = None
    recovery_verified: bool
    timeline: list[dict[str, Any]]
    markdown_report: str
    generated_at: datetime


class HealthStatusResponse(BaseModel):
    status: str
    service: str
    version: str
    timestamp: datetime
    checks: dict[str, Any] = Field(default_factory=dict)
