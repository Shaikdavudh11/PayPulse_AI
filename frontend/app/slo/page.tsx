"use client";

import React, { useCallback, useState } from "react";
import { Flame, ShieldAlert, ShieldCheck, Timer } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { AppShell } from "@/components/AppShell";
import { KpiCard } from "@/components/KpiCard";
import { SeverityBadge } from "@/components/SeverityBadge";
import { EmptyState, ErrorBanner, LoadingState } from "@/components/StatusViews";
import { usePollingQuery } from "@/hooks/usePollingQuery";
import { formatShortTime } from "@/lib/utils";
import { paypulseApi } from "@/services/api";

export default function SLOPage() {
  const [availabilityTarget, setAvailabilityTarget] = useState(99.5);
  const [p95Target, setP95Target] = useState(250);

  const fetcher = useCallback(
    () => paypulseApi.getSLOStatus("payment-service", availabilityTarget, p95Target),
    [availabilityTarget, p95Target]
  );

  const { data, loading, refreshing, error, lastUpdated, refresh } = usePollingQuery(
    fetcher,
    5000
  );

  const chartData = (data?.history || []).map((item) => ({
    time: formatShortTime(item.timestamp),
    burnRate: item.burn_rate,
    successPct: item.success_rate_pct,
  }));

  return (
    <AppShell
      title="SLO & Error Budget Burn-Rate"
      subtitle="Multi-signal reliability budget tracking with automatic deployment freeze protection"
      onRefresh={refresh}
      refreshing={refreshing}
      lastUpdated={lastUpdated}
    >
      {error && <ErrorBanner message={error} onRetry={refresh} />}

      {data?.deployment_frozen && (
        <div className="flex items-center gap-3 rounded-xl border border-rose-500/60 bg-rose-950/40 px-5 py-3 text-sm text-rose-200">
          <ShieldAlert className="h-5 w-5 shrink-0 text-rose-400" />
          <div>
            <p className="font-bold tracking-wide text-rose-100">
              DEPLOYMENT FREEZE ACTIVE — Error Budget Burn Rate at {data.burn_rate}x
            </p>
            <p className="text-xs text-rose-300">{data.recommendation}</p>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-4 rounded-xl border border-slate-800/80 bg-navy-900/80 p-4 text-xs">
        <label className="flex items-center gap-2 text-slate-300">
          Availability Target (%)
          <select
            value={availabilityTarget}
            onChange={(e) => setAvailabilityTarget(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-navy-950 px-2.5 py-1.5 text-white"
          >
            <option value={99.0}>99.0%</option>
            <option value={99.5}>99.5%</option>
            <option value={99.9}>99.9%</option>
          </select>
        </label>
        <label className="flex items-center gap-2 text-slate-300">
          P95 Latency Target (ms)
          <select
            value={p95Target}
            onChange={(e) => setP95Target(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-navy-950 px-2.5 py-1.5 text-white"
          >
            <option value={150}>150 ms</option>
            <option value={250}>250 ms</option>
            <option value={500}>500 ms</option>
          </select>
        </label>
        {data && (
          <div className="ml-auto flex items-center gap-2">
            <span className="text-slate-400">Status:</span>
            <SeverityBadge value={data.slo_status === "CRITICAL_BURN" ? "CRITICAL" : data.slo_status === "WARNING_BURN" ? "WARNING" : "HEALTHY"} />
          </div>
        )}
      </div>

      {loading && !data ? (
        <LoadingState label="Calculating live SLO error budget..." />
      ) : data ? (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              title="Error Budget Remaining"
              value={`${data.error_budget_remaining_pct.toFixed(1)}%`}
              subtitle={`Consumed: ${data.error_budget_consumed_pct.toFixed(1)}%`}
              icon={ShieldCheck}
              accent={data.error_budget_remaining_pct <= 20 ? "rose" : "emerald"}
            />
            <KpiCard
              title="Burn Rate"
              value={`${data.burn_rate.toFixed(2)}x`}
              subtitle="Freeze threshold: >= 6.0x"
              icon={Flame}
              accent={data.burn_rate >= 6 ? "rose" : data.burn_rate >= 2 ? "amber" : "cyan"}
            />
            <KpiCard
              title="Current Success Rate"
              value={`${data.current_success_rate_pct.toFixed(2)}%`}
              subtitle={`Target: ${data.availability_target_pct}%`}
              icon={ShieldCheck}
              accent={data.current_success_rate_pct >= data.availability_target_pct ? "emerald" : "rose"}
            />
            <KpiCard
              title="Avg P95 Latency"
              value={`${data.avg_p95_latency_ms.toFixed(1)} ms`}
              subtitle={`Target: <= ${data.p95_latency_target_ms} ms (${data.latency_slo_met ? "MET" : "BREACHED"})`}
              icon={Timer}
              accent={data.latency_slo_met ? "cyan" : "amber"}
            />
          </div>

          <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-5">
            <h3 className="text-sm font-semibold text-white">Error Budget Gauge</h3>
            <div className="mt-3 h-4 w-full overflow-hidden rounded-full bg-navy-950">
              <div
                className={`h-full transition-all ${
                  data.error_budget_remaining_pct <= 20
                    ? "bg-rose-500"
                    : data.error_budget_remaining_pct <= 50
                    ? "bg-amber-400"
                    : "bg-emerald-500"
                }`}
                style={{ width: `${Math.max(2, data.error_budget_remaining_pct)}%` }}
              />
            </div>
            <p className="mt-2 text-xs text-slate-400">{data.recommendation}</p>
          </div>

          <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-5">
            <h3 className="text-sm font-semibold text-white">Burn-Rate Trend (x)</h3>
            <div className="mt-4 h-64">
              {chartData.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData}>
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
                      dataKey="burnRate"
                      name="Burn Rate (x)"
                      stroke="#f43f5e"
                      fill="#f43f5e"
                      fillOpacity={0.2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <EmptyState
                  title="No SLO history yet"
                  description="Trigger synthetic payment traffic in Overview to populate burn-rate history."
                />
              )}
            </div>
          </div>
        </>
      ) : null}
    </AppShell>
  );
}
