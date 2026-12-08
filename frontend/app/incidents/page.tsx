"use client";

import React, { useCallback, useState } from "react";

import { AppShell } from "@/components/AppShell";
import { IncidentDetailModal } from "@/components/IncidentDetailModal";
import { SeverityBadge } from "@/components/SeverityBadge";
import { EmptyState, ErrorBanner, LoadingState } from "@/components/StatusViews";
import { usePollingQuery } from "@/hooks/usePollingQuery";
import type { Incident } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";
import { paypulseApi } from "@/services/api";

export default function IncidentsPage() {
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [selected, setSelected] = useState<Incident | null>(null);

  const fetcher = useCallback(
    () =>
      paypulseApi.getIncidents({
        status: statusFilter || undefined,
        severity: severityFilter || undefined,
        limit: 50,
      }),
    [statusFilter, severityFilter]
  );

  const { data, loading, refreshing, error, lastUpdated, refresh } = usePollingQuery(
    fetcher,
    5000
  );

  async function refreshModal(incidentId: string) {
    refresh();
    try {
      const updated = await paypulseApi.getIncident(incidentId);
      setSelected(updated);
    } catch {
      setSelected(null);
    }
  }

  return (
    <AppShell
      title="Incident Management & Remediation"
      subtitle="Autonomous incident creation, human approval gates, simulated recovery, and verification"
      onRefresh={refresh}
      refreshing={refreshing}
      lastUpdated={lastUpdated}
    >
      {error && <ErrorBanner message={error} onRetry={refresh} />}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
        <div className="flex flex-wrap gap-4 text-xs">
          <span>
            Active Incidents:{" "}
            <strong className="text-amber-300">{data?.active_count ?? 0}</strong>
          </span>
          <span>
            Critical Incidents:{" "}
            <strong className="text-rose-300">{data?.critical_count ?? 0}</strong>
          </span>
          <span>
            Total Recorded: <strong className="text-white">{data?.total ?? 0}</strong>
          </span>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-navy-950 px-2.5 py-1.5 text-xs text-slate-200"
          >
            <option value="">All Statuses</option>
            <option value="DETECTED">DETECTED</option>
            <option value="INVESTIGATING">INVESTIGATING</option>
            <option value="IDENTIFIED">IDENTIFIED</option>
            <option value="REMEDIATION_PENDING">REMEDIATION_PENDING</option>
            <option value="RESOLVED">RESOLVED</option>
          </select>
          <select
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-navy-950 px-2.5 py-1.5 text-xs text-slate-200"
          >
            <option value="">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
        </div>
      </div>

      {loading && !data ? (
        <LoadingState label="Loading incidents..." />
      ) : data && data.items.length > 0 ? (
        <div className="overflow-x-auto rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                <th className="pb-2 pr-3">Incident ID</th>
                <th className="pb-2 pr-3">Title & Root Cause</th>
                <th className="pb-2 pr-3">Severity</th>
                <th className="pb-2 pr-3">Status</th>
                <th className="pb-2 pr-3">Services</th>
                <th className="pb-2 pr-3">Detected</th>
                <th className="pb-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.items.map((inc) => (
                <tr key={inc.incident_id} className="hover:bg-navy-850/50">
                  <td className="py-3 pr-3 font-mono font-semibold text-cyan-400">
                    {inc.incident_id}
                  </td>
                  <td className="py-3 pr-3">
                    <p className="font-medium text-white">{inc.title}</p>
                    <p className="text-[11px] text-slate-400">
                      {inc.probable_root_cause || "Pending RCA"}
                    </p>
                  </td>
                  <td className="py-3 pr-3">
                    <SeverityBadge value={inc.severity} />
                  </td>
                  <td className="py-3 pr-3">
                    <SeverityBadge value={inc.status} />
                  </td>
                  <td className="py-3 pr-3 text-slate-300">
                    {inc.affected_services.join(", ")}
                  </td>
                  <td className="py-3 pr-3 text-slate-400">
                    {formatDateTime(inc.detected_at)}
                  </td>
                  <td className="py-3 text-right">
                    <button
                      type="button"
                      onClick={() => setSelected(inc)}
                      className="rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-1 text-xs font-semibold text-cyan-300 hover:bg-cyan-500/20"
                    >
                      Inspect
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState
          title="No incidents found"
          description="Incidents are created automatically when the AI Engine detects anomalies on synthetic payment traffic."
        />
      )}

      {selected && (
        <IncidentDetailModal
          incident={selected}
          onClose={() => setSelected(null)}
          onChanged={() => void refreshModal(selected.incident_id)}
        />
      )}
    </AppShell>
  );
}
