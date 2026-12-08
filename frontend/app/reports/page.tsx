"use client";

import React, { useCallback, useState } from "react";
import { Download, FileText } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { SeverityBadge } from "@/components/SeverityBadge";
import { EmptyState, ErrorBanner, LoadingState } from "@/components/StatusViews";
import { usePollingQuery } from "@/hooks/usePollingQuery";
import type { IncidentReport } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";
import { paypulseApi } from "@/services/api";

export default function ReportsPage() {
  const [selectedReport, setSelectedReport] = useState<IncidentReport | null>(null);
  const [reportError, setReportError] = useState<string | null>(null);

  const fetcher = useCallback(() => paypulseApi.getIncidents({ limit: 50 }), []);
  const { data, loading, refreshing, error, lastUpdated, refresh } = usePollingQuery(
    fetcher,
    10000
  );

  async function viewReport(incidentId: string) {
    setReportError(null);
    try {
      const rep = await paypulseApi.getIncidentReport(incidentId);
      setSelectedReport(rep);
    } catch (err) {
      setReportError(err instanceof Error ? err.message : "Failed to load report");
    }
  }

  function downloadMarkdown(rep: IncidentReport) {
    const blob = new Blob([rep.markdown_report], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${rep.incident_id}-post-incident-report.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <AppShell
      title="Post-Incident Reports"
      subtitle="Audit-ready Markdown and JSON reliability reports with MTTR, evidence, and approval logs"
      onRefresh={refresh}
      refreshing={refreshing}
      lastUpdated={lastUpdated}
    >
      {error && <ErrorBanner message={error} onRetry={refresh} />}
      {reportError && <ErrorBanner message={reportError} />}

      {loading && !data ? (
        <LoadingState label="Loading incidents for reporting..." />
      ) : data && data.items.length > 0 ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-2.5 rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
            <h3 className="text-sm font-semibold text-white">Select Incident</h3>
            {data.items.map((inc) => (
              <button
                key={inc.incident_id}
                type="button"
                onClick={() => void viewReport(inc.incident_id)}
                className={`w-full rounded-lg border p-3 text-left transition ${
                  selectedReport?.incident_id === inc.incident_id
                    ? "border-cyan-400/70 bg-cyan-500/15"
                    : "border-slate-800 bg-navy-950/60 hover:border-blue-500/50"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-cyan-300">
                    {inc.incident_id}
                  </span>
                  <SeverityBadge value={inc.status} />
                </div>
                <p className="mt-1 truncate text-xs text-slate-200">{inc.title}</p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  {formatDateTime(inc.detected_at)}
                </p>
              </button>
            ))}
          </div>

          <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-5 lg:col-span-2">
            {selectedReport ? (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                  <div>
                    <h3 className="flex items-center gap-2 text-base font-bold text-white">
                      <FileText className="h-4 w-4 text-cyan-400" />
                      {selectedReport.incident_id} Report
                    </h3>
                    <p className="text-xs text-slate-400">
                      MTTR: {selectedReport.mttr_seconds ?? "N/A"}s · Recovery Verified:{" "}
                      {selectedReport.recovery_verified ? "Yes" : "No"}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => downloadMarkdown(selectedReport)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-blue-600 to-cyan-600 px-3 py-1.5 text-xs font-semibold text-white hover:from-blue-500 hover:to-cyan-500"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download .md
                  </button>
                </div>

                <pre className="mt-4 max-h-[540px] overflow-y-auto whitespace-pre-wrap rounded-lg border border-slate-800 bg-navy-950 p-4 font-mono text-xs leading-relaxed text-slate-200">
                  {selectedReport.markdown_report}
                </pre>
              </div>
            ) : (
              <EmptyState
                title="Select an incident report"
                description="Choose an incident on the left to generate and export its post-incident report."
              />
            )}
          </div>
        </div>
      ) : (
        <EmptyState
          title="No incidents available for reporting"
          description="Once an incident is detected or resolved, its audit report can be generated here."
        />
      )}
    </AppShell>
  );
}
