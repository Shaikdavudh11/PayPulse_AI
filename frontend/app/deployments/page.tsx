"use client";

import React, { useCallback, useState } from "react";
import { GitBranch, RotateCcw, Rocket } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { KpiCard } from "@/components/KpiCard";
import { SeverityBadge } from "@/components/SeverityBadge";
import { ErrorBanner, LoadingState } from "@/components/StatusViews";
import { usePollingQuery } from "@/hooks/usePollingQuery";
import type { PaymentScenario } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";
import { paypulseApi } from "@/services/api";

export default function DeploymentsPage() {
  const [version, setVersion] = useState("v2.4.1");
  const [commitSha, setCommitSha] = useState("f9e8d7c");
  const [scenario, setScenario] = useState<PaymentScenario>("failure_spike");
  const [notes, setNotes] = useState("Canary rollout changing DB connection pool timeout");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const fetcher = useCallback(() => paypulseApi.getDeployments(), []);
  const { data, loading, refreshing, error, lastUpdated, refresh } = usePollingQuery(
    fetcher,
    5000
  );

  async function handleDeploy(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setFeedback(null);
    try {
      await paypulseApi.simulateDeploy({
        version,
        commit_sha: commitSha,
        scenario,
        notes,
      });
      setFeedback(`Simulated rollout of ${version} (${commitSha}) with scenario '${scenario}'.`);
      refresh();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Deployment simulation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleRollback() {
    setBusy(true);
    setFeedback(null);
    try {
      await paypulseApi.rollbackDeployment();
      setFeedback("Rolled back payment-service to previous stable release and restored normal traffic.");
      refresh();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Rollback failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell
      title="Deployments & Canary Rollback"
      subtitle="Simulate bad releases, correlate deployment regressions with telemetry, and execute safe rollbacks"
      onRefresh={refresh}
      refreshing={refreshing}
      lastUpdated={lastUpdated}
    >
      {error && <ErrorBanner message={error} onRetry={refresh} />}

      {loading && !data ? (
        <LoadingState label="Loading deployment history..." />
      ) : data ? (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <KpiCard
              title="Active Version"
              value={data.active_version}
              subtitle="Currently serving synthetic traffic"
              icon={GitBranch}
              accent="cyan"
            />
            <KpiCard
              title="Previous Version"
              value={data.previous_version || "None"}
              subtitle="Instant rollback target"
              icon={RotateCcw}
              accent="blue"
            />
            <KpiCard
              title="Recorded Releases"
              value={data.history.length}
              subtitle="Deploys & rollbacks audited"
              icon={Rocket}
              accent="emerald"
            />
          </div>

          <form
            onSubmit={handleDeploy}
            className="space-y-4 rounded-xl border border-slate-800/80 bg-navy-900/80 p-5"
          >
            <h2 className="text-sm font-semibold text-white">
              Simulate Release Rollout or Canary Regression
            </h2>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <input
                value={version}
                onChange={(e) => setVersion(e.target.value)}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 font-mono text-xs text-white"
                placeholder="v2.4.1"
              />
              <input
                value={commitSha}
                onChange={(e) => setCommitSha(e.target.value)}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 font-mono text-xs text-white"
                placeholder="commit SHA"
              />
              <select
                value={scenario}
                onChange={(e) => setScenario(e.target.value as PaymentScenario)}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs text-white"
              >
                <option value="failure_spike">failure_spike (DB regression)</option>
                <option value="high_latency">high_latency (tail latency)</option>
                <option value="upstream_failure">upstream_failure (503 errors)</option>
                <option value="service_outage">service_outage (critical)</option>
                <option value="normal">normal (healthy release)</option>
              </select>
            </div>
            <input
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs text-white"
              placeholder="Release notes..."
            />
            <div className="flex flex-wrap gap-3">
              <button
                type="submit"
                disabled={busy}
                className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-amber-600 to-rose-600 px-4 py-2 text-xs font-semibold text-white hover:from-amber-500 hover:to-rose-500 disabled:opacity-50"
              >
                <Rocket className="h-4 w-4" />
                Simulate Deployment
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={handleRollback}
                className="inline-flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-4 py-2 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-50"
              >
                <RotateCcw className="h-4 w-4" />
                Rollback to Previous Version
              </button>
            </div>
            {feedback && <p className="text-xs text-cyan-300">{feedback}</p>}
          </form>

          <div className="overflow-x-auto rounded-xl border border-slate-800/80 bg-navy-900/80 p-5">
            <h3 className="text-sm font-semibold text-white">Deployment & Rollback Timeline</h3>
            <table className="mt-3 w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                  <th className="pb-2 pr-3">Version</th>
                  <th className="pb-2 pr-3">Commit</th>
                  <th className="pb-2 pr-3">Action</th>
                  <th className="pb-2 pr-3">Status</th>
                  <th className="pb-2 pr-3">Notes</th>
                  <th className="pb-2">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {data.history.map((item, idx) => (
                  <tr key={idx}>
                    <td className="py-2.5 pr-3 font-mono font-semibold text-cyan-300">{item.version}</td>
                    <td className="py-2.5 pr-3 font-mono text-slate-400">{item.commit_sha}</td>
                    <td className="py-2.5 pr-3 uppercase text-slate-200">{item.action}</td>
                    <td className="py-2.5 pr-3"><SeverityBadge value={item.status} /></td>
                    <td className="py-2.5 pr-3 text-slate-300">{item.notes}</td>
                    <td className="py-2.5 text-slate-400">{formatDateTime(item.timestamp)}</td>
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
