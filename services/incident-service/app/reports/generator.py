"""Post-incident JSON and Markdown report generator."""

from datetime import datetime, timezone

from app.models.incident import Incident, IncidentReportResponse


def _ensure_utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def build_incident_report(incident: Incident) -> IncidentReportResponse:
    """Generate a structured JSON + Markdown post-incident report."""
    now = datetime.now(timezone.utc)
    detected_utc = _ensure_utc(incident.detected_at)
    resolved_utc = _ensure_utc(incident.resolved_at) if incident.resolved_at else None

    mttr_seconds: float | None = None
    if resolved_utc is not None:
        mttr_seconds = round(max(0.0, (resolved_utc - detected_utc).total_seconds()), 2)

    approval_audit = {
        "approved": bool(incident.approved_by),
        "approved_by": incident.approved_by,
        "approval_comment": incident.approval_comment,
        "approved_at": incident.approved_at.isoformat() if incident.approved_at else None,
    }

    remediation_summary = incident.remediation_details
    recovery_verified = bool(
        remediation_summary and remediation_summary.get("verified") is True
    )

    evidence_md = "\n".join(f"- {item}" for item in incident.supporting_evidence) or "- None recorded"
    rec_md = "\n".join(f"{idx}. {item}" for idx, item in enumerate(incident.ai_recommendations, start=1)) or "1. None recorded"
    timeline_md = "\n".join(
        f"- `{entry.get('timestamp')}` **{entry.get('event')}** ({entry.get('actor')}): {entry.get('details')}"
        for entry in incident.timeline
    )

    markdown = f"""# PayPulse AI — Post-Incident Report ({incident.incident_id})

**Title:** {incident.title}  
**Severity:** {incident.severity} | **Status:** {incident.status}  
**Correlation ID:** `{incident.correlation_id}`  
**Detected At:** {detected_utc.isoformat()}  
**Resolved At:** {resolved_utc.isoformat() if resolved_utc else "Unresolved"}  
**MTTR (seconds):** {mttr_seconds if mttr_seconds is not None else "N/A"}

## Affected Services
{", ".join(incident.affected_services)}

## Probable Root Cause
{incident.probable_root_cause or "Pending investigation"} (Confidence: {incident.confidence if incident.confidence is not None else "N/A"}%)

## Business Impact
{incident.business_impact or "Synthetic transaction reliability impact assessed via AI Engine."}

## Supporting Evidence
{evidence_md}

## AI Recovery Recommendations
{rec_md}

## Approval & Remediation Audit
- **Approved By:** {incident.approved_by or "Pending"}
- **Approval Comment:** {incident.approval_comment or "N/A"}
- **Simulated Action:** `{incident.simulated_remediation_action or "N/A"}`
- **Recovery Verified:** {"Yes" if recovery_verified else "No / Dry-Run"}
- **Resolution Notes:** {incident.resolution_notes or "N/A"}

## Incident Timeline
{timeline_md}
"""

    return IncidentReportResponse(
        incident_id=incident.incident_id,
        title=incident.title,
        severity=incident.severity,
        status=incident.status,
        detected_at=detected_utc,
        resolved_at=resolved_utc,
        mttr_seconds=mttr_seconds,
        affected_services=incident.affected_services,
        probable_root_cause=incident.probable_root_cause,
        confidence=incident.confidence,
        supporting_evidence=incident.supporting_evidence,
        ai_recommendations=incident.ai_recommendations,
        approval_audit=approval_audit,
        remediation_summary=remediation_summary,
        recovery_verified=recovery_verified,
        timeline=incident.timeline,
        markdown_report=markdown,
        generated_at=now,
    )
