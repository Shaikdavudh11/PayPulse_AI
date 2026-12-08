"use client";

import React, { useCallback, useState } from "react";
import {
  Activity,
  AlertOctagon,
  BrainCircuit,
  CheckCircle2,
  Clock,
  CreditCard,
  Gauge,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { AppShell } from "@/components/AppShell";
import { IncidentDetailModal } from "@/components/IncidentDetailModal";
import { KpiCard } from "@/components/KpiCard";
import { ScenarioControls } from "@/components/ScenarioControls";
import { SeverityBadge } from "@/components/SeverityBadge";
import { EmptyState, ErrorBanner, LoadingState } from "@/components/StatusViews";
import { usePollingQuery } from "@/hooks/usePollingQuery";
import type { Incident } from "@/lib/types";
import { formatDateTime, formatShortTime } from "@/lib/utils";
import { paypulseApi } from "@/services/api";

export default function DashboardOverviewPage() {
  const [selectedIncident, setSelectedIncident] = useState<Incident | null>(null);

  const fetchOverview = useCallback(async () => {
    const [stats, simStatus, metrics, insights, incidents] = await Promise.all([
      paypulseApi.getPaymentStats(),
      paypulseApi.getSimulatorStatus(),
      paypulseApi.getTelemetryMetrics("payment-service", 60, 30),
      paypulseApi.getAIInsights(true, 20),
      paypulseApi.getIncidents({ limit: 10 }),
    ]);
    return { stats, simStatus, metrics, insights, incidents };
  }, []);

  const { data, loading, refreshing, error, lastUpdated, refresh } = usePollingQuery(
    fetchOverview,
    5000
  );

  const latencySeries = (data?.metrics.items || [])
    .slice()
    .reverse()
    .map((m) => ({
      time: formatShortTime(m.timestamp),
      avgLatency: Math.round(m.avg_latency_ms),
      p95Latency: Math.round(m.p95_latency_ms),
      failurePct: Number((m.failure_rate * 100).toFixed(1)),
    }));

  const statusChartData = data
    ? [
        { status: "SUCCESS", count: data.stats.successful_transactions },
        { status: "FAILED", count: data.stats.failed_transactions },
        { status: "TIMEOUT", count: data.stats.timeout_transactions },
        { status: "PENDING", count: data.stats.pending_transactions },
      ]
    : [];

  return (
    <AppShell
      title="Platform Reliability Overview"
      subtitle="Live synthetic payment health, AI anomaly intelligence, and incident automation"
      onRefresh={refresh}
      refreshing={refreshing}
      lastUpdated={lastUpdated}
    >
      {error && <ErrorBanner message={error} onRetry={refresh} />}

      <ScenarioControls status={data?.simStatus || null} onUpdated={refresh} />

      {loading && !data ? (
        <LoadingState label="Connecting to PayPulse AI Gateway..." />
      ) : data ? (
        <>
          {/* 9 Required KPIs */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <KpiCard
              title="Total Transactions"
              value={data.stats.total_transactions}
              subtitle={`Active scenario: ${data.stats.active_scenario}`}
              icon={CreditCard}
              accent="blue"
            />
            <KpiCard
              title="Successful Transactions"
              value={data.stats.successful_transactions}
              subtitle="Completed synthetic payments"
              icon={CheckCircle2}
              accent="emerald"
            />
            <KpiCard
              title="Failed Transactions"
              value={data.stats.failed_transactions + data.stats.timeout_transactions}
              subtitle={`${data.stats.failed_transactions} failed · ${data.stats.timeout_transactions} timeout`}
              icon={XCircle}
              accent="rose"
            />
            <KpiCard
              title="Success Rate"
              value={`${data.stats.success_rate.toFixed(2)}%`}
              subtitle={`Failure rate: ${data.stats.failure_rate.toFixed(2)}%`}
              icon={Activity}
              accent={data.stats.success_rate >= 95 ? "emerald" : "rose"}
            />
            <KpiCard
              title="Average Latency"
              value={`${data.stats.avg_latency_ms.toFixed(1)} ms`}
              subtitle="Mean synthetic processing time"
              icon={Clock}
              accent="cyan"
            />
            <KpiCard
              title="P95 Latency"
              value={`${data.stats.p95_latency_ms.toFixed(1)} ms`}
              subtitle="95th percentile tail latency"
              icon={Gauge}
              accent={data.stats.p95_latency_ms > 500 ? "amber" : "cyan"}
            />
            <KpiCard
              title="Active Incidents"
              value={data.incidents.active_count}
              subtitle={`${data.incidents.total} total recorded`}
              icon={AlertOctagon}
              accent={data.incidents.active_count > 0 ? "amber" : "emerald"}
            />
            <KpiCard
              title="Critical Incidents"
              value={data.incidents.critical_count}
              subtitle="Requiring immediate SRE triage"
              icon={ShieldAlert}
              accent={data.incidents.critical_count > 0 ? "rose" : "emerald"}
            />
            <KpiCard
              title="AI Anomalies"
              value={data.insights.total}
              subtitle="Detected by IsolationForest + Z-score"
              icon={BrainCircuit}
              accent="blue"
            />
          </div>

          {/* Charts */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
              <h3 className="text-sm font-semibold text-white">
                Latency Trend (Avg vs P95 ms)
              </h3>
              <p className="mt-0.5 text-xs text-slate-400">
                Aggregated telemetry snapshots from Telemetry Service
              </p>
              <div className="mt-4 h-64">
                {latencySeries.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={latencySeries}>
                      <defs>
                        <linearGradient id="p95Grad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="#06b6d4" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                      <YAxis stroke="#64748b" fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#091124",
                          borderColor: "#1e3a5f",
                          borderRadius: 8,
                          fontSize: 12,
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey="p95Latency"
                        name="P95 Latency (ms)"
                        stroke="#06b6d4"
                        fill="url(#p95Grad)"
                      />
                      <Area
                        type="monotone"
                        dataKey="avgLatency"
                        name="Avg Latency (ms)"
                        stroke="#3b82f6"
                        fillOpacity={0.1}
                        fill="#3b82f6"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : (
                  <EmptyState
                    title="No telemetry series yet"
                    description="Activate a scenario above to generate synthetic payment telemetry."
                  />
                )}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
              <h3 className="text-sm font-semibold text-white">
                Transaction Status Distribution
              </h3>
              <p className="mt-0.5 text-xs text-slate-400">
                Live breakdown from Payment Service statistics API
              </p>
              <div className="mt-4 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={statusChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="status" stroke="#64748b" fontSize={11} />
                    <YAxis stroke="#64748b" fontSize={11} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#091124",
                        borderColor: "#1e3a5f",
                        borderRadius: 8,
                        fontSize: 12,
                      }}
                    />
                    <Bar dataKey="count" name="Transactions" fill="#3b82f6" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Active Incidents & Latest AI Diagnosis */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
              <h3 className="text-sm font-semibold text-white">Recent Incidents</h3>
              <p className="mt-0.5 text-xs text-slate-400">
                Click an incident to review RCA evidence, approve, and remediate
              </p>
              <div className="mt-3 space-y-2.5">
                {data.incidents.items.length === 0 ? (
                  <EmptyState
                    title="No incidents detected"
                    description="Trigger Failure Spike or Service Outage above to test autonomous incident detection."
                  />
                ) : (
                  data.incidents.items.slice(0, 5).map((inc) => (
                    <button
                      key={inc.incident_id}
                      type="button"
                      onClick={() => setSelectedIncident(inc)}
                      className="flex w-full items-center justify-between gap-3 rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-left hover:border-cyan-500/50"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-cyan-400">
                            {inc.incident_id}
                          </span>
                          <SeverityBadge value={inc.severity} />
                          <SeverityBadge value={inc.status} />
                        </div>
                        <p className="mt-1 truncate text-xs font-medium text-slate-200">
                          {inc.title}
                        </p>
                      </div>
                      <span className="shrink-0 text-[11px] text-slate-500">
                        {formatDateTime(inc.detected_at)}
                      </span>
                    </button>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
              <h3 className="text-sm font-semibold text-white">Latest AI Insights</h3>
              <p className="mt-0.5 text-xs text-slate-400">
                Evidence-grounded root cause assessments from AI Engine
              </p>
              <div className="mt-3 space-y-2.5">
                {data.insights.items.length === 0 ? (
                  <EmptyState
                    title="No anomalies flagged"
                    description="AI Engine is monitoring telemetry snapshots for statistical and ML deviations."
                  />
                ) : (
                  data.insights.items.slice(0, 5).map((ins) => (
                    <div
                      key={ins.analysis_id}
                      className="rounded-lg border border-slate-800 bg-navy-950/60 p-3"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs text-blue-300">
                            {ins.analysis_id}
                          </span>
                          <SeverityBadge value={ins.severity} />
                        </div>
                        <span className="text-xs font-semibold text-cyan-300">
                          {ins.confidence}% confidence
                        </span>
                      </div>
                      <p className="mt-1 text-xs font-medium text-white">
                        {ins.probable_root_cause}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-400">
                        Anomaly score: {ins.anomaly_score} · Mode: {ins.analysis_mode}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </>
      ) : null}

      {selectedIncident && (
        <IncidentDetailModal
          incident={selectedIncident}
          onClose={() => setSelectedIncident(null)}
          onChanged={() => {
            setSelectedIncident(null);
            refresh();
          }}
        />
      )}
    </AppShell>
  );
}
