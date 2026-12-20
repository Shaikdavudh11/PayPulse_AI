"use client";

import React, { useCallback, useState } from "react";
import { AlertTriangle, Clock, Database, RefreshCw, Wrench } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { KpiCard } from "@/components/KpiCard";
import { SeverityBadge } from "@/components/SeverityBadge";
import { ErrorBanner, LoadingState } from "@/components/StatusViews";
import { usePollingQuery } from "@/hooks/usePollingQuery";
import { paypulseApi } from "@/services/api";

export default function DBInspectorPage() {
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const fetcher = useCallback(() => paypulseApi.getDBDiagnostics(), []);
  const { data, loading, refreshing, error, lastUpdated, refresh } = usePollingQuery(
    fetcher,
    5000
  );

  async function handleDrainPool() {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await paypulseApi.drainDBPool();
      setFeedback(res.message);
      refresh();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Failed to drain DB pool");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell
      title="Database Pool & Slow-Query Inspector"
      subtitle="Inspect synthetic PostgreSQL connection pool saturation, lock-wait queues, and active slow queries"
      onRefresh={refresh}
      refreshing={refreshing}
      lastUpdated={lastUpdated}
    >
      {error && <ErrorBanner message={error} onRetry={refresh} />}

      {loading && !data ? (
        <LoadingState label="Inspecting database connection pool..." />
      ) : data ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
            <div className="flex items-center gap-3 text-xs">
              <Database className="h-5 w-5 text-cyan-400" />
              <span className="font-semibold text-white">{data.database}</span>
              <SeverityBadge value={data.status} />
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={handleDrainPool}
              className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-emerald-600 to-cyan-600 px-4 py-2 text-xs font-semibold text-white hover:from-emerald-500 hover:to-cyan-500 disabled:opacity-50"
            >
              {busy ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Wrench className="h-4 w-4" />}
              Drain Idle Connections & Reset Pool
            </button>
          </div>

          {feedback && (
            <p className="rounded-lg border border-emerald-500/30 bg-emerald-950/30 px-4 py-2 text-xs text-emerald-200">
              {feedback}
            </p>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              title="Active Connections"
              value={`${data.active_connections} / ${data.pool_size}`}
              subtitle={`Utilization: ${data.utilization_pct}%`}
              icon={Database}
              accent={data.utilization_pct >= 85 ? "rose" : "cyan"}
            />
            <KpiCard
              title="Idle in Transaction"
              value={data.idle_in_transaction}
              subtitle="Stuck sessions holding locks"
              icon={AlertTriangle}
              accent={data.idle_in_transaction >= 10 ? "rose" : "amber"}
            />
            <KpiCard
              title="Waiting Requests"
              value={data.waiting_requests}
              subtitle="Queued awaiting pool slot"
              icon={Clock}
              accent={data.waiting_requests > 0 ? "rose" : "emerald"}
            />
            <KpiCard
              title="Avg Lock Wait"
              value={`${data.avg_lock_wait_ms.toFixed(1)} ms`}
              subtitle={`Scenario: ${data.active_scenario}`}
              icon={Clock}
              accent={data.avg_lock_wait_ms > 200 ? "amber" : "emerald"}
            />
          </div>

          <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-5">
            <h3 className="text-sm font-semibold text-white">Connection Pool Saturation</h3>
            <div className="mt-3 h-4 w-full overflow-hidden rounded-full bg-navy-950">
              <div
                className={`h-full transition-all ${
                  data.utilization_pct >= 85
                    ? "bg-rose-500"
                    : data.utilization_pct >= 65
                    ? "bg-amber-400"
                    : "bg-cyan-500"
                }`}
                style={{ width: `${Math.min(100, Math.max(2, data.utilization_pct))}%` }}
              />
            </div>
          </div>

          <div className="overflow-x-auto rounded-xl border border-slate-800/80 bg-navy-900/80 p-5">
            <h3 className="text-sm font-semibold text-white">Active & Slow Queries (`pg_stat_activity` view)</h3>
            <table className="mt-3 w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                  <th className="pb-2 pr-3">PID</th>
                  <th className="pb-2 pr-3">State</th>
                  <th className="pb-2 pr-3">Duration</th>
                  <th className="pb-2 pr-3">Wait Event</th>
                  <th className="pb-2">Query</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {data.slow_queries.map((q) => (
                  <tr key={q.pid}>
                    <td className="py-2.5 pr-3 font-mono text-cyan-300">{q.pid}</td>
                    <td className="py-2.5 pr-3 text-slate-200">{q.state}</td>
                    <td className="py-2.5 pr-3 font-mono text-amber-300">{q.duration_ms.toFixed(1)} ms</td>
                    <td className="py-2.5 pr-3 text-rose-300">{q.wait_event}</td>
                    <td className="py-2.5 font-mono text-[11px] text-slate-300">{q.query}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </AppShell>
  );
}
