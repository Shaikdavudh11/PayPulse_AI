"use client";

import React, { useCallback, useState } from "react";
import { BrainCircuit, Sparkles } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { SeverityBadge } from "@/components/SeverityBadge";
import { EmptyState, ErrorBanner, LoadingState } from "@/components/StatusViews";
import { usePollingQuery } from "@/hooks/usePollingQuery";
import { formatDateTime } from "@/lib/utils";
import { paypulseApi } from "@/services/api";

export default function AIIntelligencePage() {
  const [anomalyOnly, setAnomalyOnly] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const fetcher = useCallback(
    () => paypulseApi.getAIInsights(anomalyOnly, 40),
    [anomalyOnly]
  );

  const { data, loading, refreshing, error, lastUpdated, refresh } = usePollingQuery(
    fetcher,
    6000
  );

  async function runLiveDiagnostics() {
    setAnalyzing(true);
    setActionMessage(null);
    try {
      const [stats, services] = await Promise.all([
        paypulseApi.getPaymentStats(),
        paypulseApi.getTelemetryServices(),
      ]);
      const paySvc = services.services.find((s) => s.service_name === "payment-service");
      await paypulseApi.runManualAIAnalysis({
        service_name: "payment-service",
        failure_rate: Number((stats.failure_rate / 100).toFixed(4)),
        transaction_volume: stats.total_transactions,
        avg_latency_ms: stats.avg_latency_ms,
        p95_latency_ms: stats.p95_latency_ms,
        timeout_rate: Number((stats.timeout_rate / 100).toFixed(4)),
        error_rate: Number((stats.failure_rate / 100).toFixed(4)),
        availability: paySvc?.availability ?? (stats.success_rate >= 90 ? 0.99 : 0.8),
        db_connection_utilization: paySvc?.db_connection_utilization ?? 0.35,
      });
      setActionMessage("Completed live Scikit-learn + RCA evaluation on current payment metrics.");
      refresh();
    } catch (err) {
      setActionMessage(err instanceof Error ? err.message : "AI analysis request failed");
    } finally {
      setAnalyzing(false);
    }
  }

  return (
    <AppShell
      title="AI Intelligence & Root Cause Engine"
      subtitle="IsolationForest + Z-score anomaly detection, cross-signal correlation, and evidence-grounded RCA"
      onRefresh={refresh}
      refreshing={refreshing}
      lastUpdated={lastUpdated}
    >
      {error && <ErrorBanner message={error} onRetry={refresh} />}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
        <div className="flex items-center gap-3">
          <BrainCircuit className="h-5 w-5 text-cyan-400" />
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={anomalyOnly}
              onChange={(e) => setAnomalyOnly(e.target.checked)}
              className="rounded border-slate-600 bg-navy-950 text-cyan-500"
            />
            Show anomalous diagnoses only
          </label>
        </div>

        <button
          type="button"
          disabled={analyzing}
          onClick={runLiveDiagnostics}
          className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-blue-600 to-cyan-600 px-4 py-2 text-xs font-semibold text-white hover:from-blue-500 hover:to-cyan-500 disabled:opacity-50"
        >
          <Sparkles className="h-4 w-4" />
          {analyzing ? "Analyzing Live Metrics..." : "Analyze Current Payment Snapshot"}
        </button>
      </div>

      {actionMessage && (
        <p className="rounded-lg border border-cyan-500/30 bg-cyan-950/30 px-4 py-2 text-xs text-cyan-200">
          {actionMessage}
        </p>
      )}

      {loading && !data ? (
        <LoadingState label="Loading AI insights..." />
      ) : data && data.items.length > 0 ? (
        <div className="space-y-4">
          {data.items.map((ins) => (
            <div
              key={ins.analysis_id}
              className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-bold text-cyan-400">
                    {ins.analysis_id}
                  </span>
                  <SeverityBadge value={ins.severity} />
                  <span className="rounded-md bg-navy-950 px-2 py-0.5 text-[11px] text-slate-300">
                    {ins.service_name}
                  </span>
                  <span className="rounded-md border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-[11px] text-blue-300">
                    {ins.analysis_mode}
                  </span>
                </div>
                <div className="text-right text-xs text-slate-400">
                  <span className="font-semibold text-white">
                    Confidence: {ins.confidence}%
                  </span>{" "}
                  · Anomaly Score:{" "}
                  <span className="font-mono text-cyan-300">{ins.anomaly_score}</span> ·{" "}
                  {formatDateTime(ins.created_at)}
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-4 lg:grid-cols-3">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Probable Root Cause
                  </p>
                  <p className="mt-1 text-sm font-semibold text-white">
                    {ins.probable_root_cause}
                  </p>
                  <p className="mt-1.5 text-xs text-slate-300">
                    {ins.rca_output.incident_summary}
                  </p>
                  <p className="mt-2 text-xs text-amber-300/90">
                    {ins.rca_output.business_impact}
                  </p>
                  {ins.anomaly_details?.breached_metrics?.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {ins.anomaly_details.breached_metrics.map((m) => (
                        <span
                          key={m}
                          className="rounded bg-rose-500/15 px-1.5 py-0.5 font-mono text-[10px] text-rose-300"
                        >
                          {m}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Supporting Evidence
                  </p>
                  <ul className="mt-1.5 space-y-1 text-xs text-slate-300">
                    {ins.rca_output.supporting_evidence.map((ev, i) => (
                      <li key={i}>• {ev}</li>
                    ))}
                  </ul>
                  {ins.rca_output.alternative_causes.length > 0 && (
                    <>
                      <p className="mt-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        Alternative Explanations
                      </p>
                      <ul className="mt-1 space-y-0.5 text-xs text-slate-400">
                        {ins.rca_output.alternative_causes.map((alt, i) => (
                          <li key={i}>- {alt}</li>
                        ))}
                      </ul>
                    </>
                  )}
                </div>

                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Recommended Safe Actions
                  </p>
                  <ol className="mt-1.5 list-decimal space-y-1 pl-4 text-xs text-slate-300">
                    {ins.rca_output.recommended_actions.map((act, i) => (
                      <li key={i}>{act}</li>
                    ))}
                  </ol>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <EmptyState
          title="No AI analyses recorded yet"
          description="Click 'Analyze Current Payment Snapshot' above or trigger a scenario in Overview."
          actionLabel="Analyze Current Snapshot"
          onAction={runLiveDiagnostics}
        />
      )}
    </AppShell>
  );
}
