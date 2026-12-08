"use client";

import React, { useState } from "react";
import { CheckCircle2, FileText, PlayCircle, ShieldCheck, X } from "lucide-react";
import type { Incident, IncidentReport } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";
import { getOperatorName, paypulseApi } from "@/services/api";
import { SeverityBadge } from "@/components/SeverityBadge";

export function IncidentDetailModal({
  incident,
  onClose,
  onChanged,
}: {
  incident: Incident;
  onClose: () => void;
  onChanged: () => void;
}) {
  const [comment, setComment] = useState("Approved safe synthetic recovery procedure.");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<IncidentReport | null>(null);

  const operator = getOperatorName();

  async function handleApprove() {
    setBusy(true);
    setError(null);
    try {
      await paypulseApi.approveIncident(incident.incident_id, operator, comment);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleRemediate() {
    setBusy(true);
    setError(null);
    try {
      await paypulseApi.remediateIncident(
        incident.incident_id,
        operator,
        "Simulated remediation triggered from PayPulse AI console."
      );
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Remediation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleLoadReport() {
    setBusy(true);
    setError(null);
    try {
      const rep = await paypulseApi.getIncidentReport(incident.incident_id);
      setReport(rep);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load report");
    } finally {
      setBusy(false);
    }
  }

  const canApprove = incident.status !== "RESOLVED" && !incident.approved_by;
  const canRemediate = incident.status === "REMEDIATION_PENDING" && Boolean(incident.approved_by);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl border border-slate-700/80 bg-navy-900 p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs font-semibold text-cyan-400">
                {incident.incident_id}
              </span>
              <SeverityBadge value={incident.severity} />
              <SeverityBadge value={incident.status} />
            </div>
            <h2 className="mt-2 text-lg font-bold text-white">{incident.title}</h2>
            <p className="mt-1 text-xs text-slate-400">
              Detected {formatDateTime(incident.detected_at)} · Correlation ID:{" "}
              <span className="font-mono text-slate-300">{incident.correlation_id}</span>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
            aria-label="Close detail"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-4 space-y-5">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Probable Root Cause
              </p>
              <p className="mt-1.5 text-sm font-semibold text-cyan-300">
                {incident.probable_root_cause || "Investigating"}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                AI Confidence: {incident.confidence ?? "N/A"}% · Services:{" "}
                {incident.affected_services.join(", ")}
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Business Impact & Action
              </p>
              <p className="mt-1.5 text-xs text-slate-200">
                {incident.business_impact || "Impact under active assessment."}
              </p>
              <p className="mt-2 font-mono text-[11px] text-blue-300">
                Remediation: {incident.simulated_remediation_action || "restore_normal_baseline"}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-navy-950/60 p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Supporting Evidence
              </h3>
              <ul className="mt-2 space-y-1.5 text-xs text-slate-300">
                {incident.supporting_evidence.map((ev, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="text-cyan-400">•</span>
                    <span>{ev}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-navy-950/60 p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                AI Recovery Recommendations
              </h3>
              <ol className="mt-2 list-decimal space-y-1.5 pl-4 text-xs text-slate-300">
                {incident.ai_recommendations.map((rec, i) => (
                  <li key={i}>{rec}</li>
                ))}
              </ol>
            </div>
          </div>

          {/* Human Approval & Simulated Remediation Controls */}
          <div className="rounded-xl border border-blue-500/30 bg-blue-950/20 p-4">
            <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-blue-300">
              <ShieldCheck className="h-4 w-4" />
              Human-in-the-Loop Remediation Workflow
            </h3>

            {canApprove && (
              <div className="mt-3 space-y-2">
                <input
                  type="text"
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs text-white focus:border-cyan-500 focus:outline-none"
                  placeholder="Approval audit comment..."
                />
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleApprove}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
                >
                  <ShieldCheck className="h-4 w-4" />
                  Approve Simulated Remediation ({operator})
                </button>
              </div>
            )}

            {canRemediate && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs text-emerald-300">
                  Approved by <span className="font-semibold">{incident.approved_by}</span> at{" "}
                  {formatDateTime(incident.approved_at)}. Ready for synthetic execution.
                </p>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleRemediate}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-emerald-600 to-cyan-600 px-4 py-2 text-xs font-semibold text-white hover:from-emerald-500 hover:to-cyan-500 disabled:opacity-50"
                >
                  <PlayCircle className="h-4 w-4" />
                  Execute Simulated Recovery & Verify
                </button>
              </div>
            )}

            {incident.status === "RESOLVED" && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-xs text-emerald-300">
                  <CheckCircle2 className="h-4 w-4" />
                  <span>
                    {incident.remediation_details?.summary ||
                      incident.resolution_notes ||
                      "Incident resolved and verified."}
                  </span>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleLoadReport}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25"
                >
                  <FileText className="h-3.5 w-3.5" />
                  Generate Incident Report
                </button>
              </div>
            )}

            {error && <p className="mt-2 text-xs text-rose-400">{error}</p>}
          </div>

          {report && (
            <div className="rounded-xl border border-slate-700 bg-navy-950 p-4">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
                  Post-Incident Report (MTTR: {report.mttr_seconds ?? "N/A"}s)
                </h3>
                <span className="text-xs text-emerald-400">
                  Recovery Verified: {report.recovery_verified ? "Yes" : "No"}
                </span>
              </div>
              <pre className="mt-3 max-h-60 overflow-y-auto whitespace-pre-wrap font-mono text-xs text-slate-300">
                {report.markdown_report}
              </pre>
            </div>
          )}

          {/* Timeline */}
          <div className="rounded-xl border border-slate-800 bg-navy-950/60 p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Incident Timeline
            </h3>
            <div className="mt-3 space-y-2.5">
              {incident.timeline.map((entry, idx) => (
                <div
                  key={idx}
                  className="flex items-start justify-between gap-4 border-l-2 border-cyan-500/40 pl-3 text-xs"
                >
                  <div>
                    <span className="font-semibold text-white">{entry.event}</span>{" "}
                    <span className="text-slate-400">by {entry.actor}</span>
                    <p className="mt-0.5 text-slate-300">{entry.details}</p>
                  </div>
                  <span className="shrink-0 font-mono text-[11px] text-slate-500">
                    {formatDateTime(entry.timestamp)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
