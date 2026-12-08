"use client";

import React, { useCallback, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { AppShell } from "@/components/AppShell";
import { ScenarioControls } from "@/components/ScenarioControls";
import { SeverityBadge } from "@/components/SeverityBadge";
import { EmptyState, ErrorBanner, LoadingState } from "@/components/StatusViews";
import { usePollingQuery } from "@/hooks/usePollingQuery";
import { formatCurrency, formatDateTime } from "@/lib/utils";
import { paypulseApi } from "@/services/api";

export default function PaymentMonitoringPage() {
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [scenarioFilter, setScenarioFilter] = useState<string>("");

  const fetcher = useCallback(async () => {
    const [stats, simStatus, list] = await Promise.all([
      paypulseApi.getPaymentStats(),
      paypulseApi.getSimulatorStatus(),
      paypulseApi.getPayments({
        status: statusFilter || undefined,
        scenario: scenarioFilter || undefined,
        limit: 50,
      }),
    ]);
    return { stats, simStatus, list };
  }, [statusFilter, scenarioFilter]);

  const { data, loading, refreshing, error, lastUpdated, refresh } = usePollingQuery(fetcher, 5000);

  const errorChartData = data
    ? Object.entries(data.stats.error_breakdown).map(([code, count]) => ({
        code,
        count,
      }))
    : [];

  return (
    <AppShell
      title="Synthetic Payment Monitoring"
      subtitle="Real-time synthetic transactions, failure codes, latency distribution, and scenario simulator"
      onRefresh={refresh}
      refreshing={refreshing}
      lastUpdated={lastUpdated}
    >
      {error && <ErrorBanner message={error} onRetry={refresh} />}

      <ScenarioControls status={data?.simStatus || null} onUpdated={refresh} />

      {/* Filters & Error Breakdown */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="text-sm font-semibold text-white">
              Recent Synthetic Transactions ({data?.list.total ?? 0})
            </h3>
            <div className="flex flex-wrap gap-2">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-lg border border-slate-700 bg-navy-950 px-2.5 py-1.5 text-xs text-slate-200"
              >
                <option value="">All Statuses</option>
                <option value="SUCCESS">SUCCESS</option>
                <option value="FAILED">FAILED</option>
                <option value="TIMEOUT">TIMEOUT</option>
                <option value="PENDING">PENDING</option>
              </select>
              <select
                value={scenarioFilter}
                onChange={(e) => setScenarioFilter(e.target.value)}
                className="rounded-lg border border-slate-700 bg-navy-950 px-2.5 py-1.5 text-xs text-slate-200"
              >
                <option value="">All Scenarios</option>
                <option value="normal">normal</option>
                <option value="failure_spike">failure_spike</option>
                <option value="high_latency">high_latency</option>
                <option value="service_outage">service_outage</option>
                <option value="upstream_failure">upstream_failure</option>
              </select>
            </div>
          </div>

          {loading && !data ? (
            <div className="mt-4">
              <LoadingState />
            </div>
          ) : data && data.list.items.length > 0 ? (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                    <th className="pb-2 pr-3">Reference</th>
                    <th className="pb-2 pr-3">Method</th>
                    <th className="pb-2 pr-3">Amount</th>
                    <th className="pb-2 pr-3">Status</th>
                    <th className="pb-2 pr-3">Latency</th>
                    <th className="pb-2 pr-3">Error / Scenario</th>
                    <th className="pb-2">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {data.list.items.map((txn) => (
                    <tr key={txn.id} className="hover:bg-navy-850/50">
                      <td className="py-2.5 pr-3 font-mono text-cyan-300">
                        {txn.transaction_ref}
                      </td>
                      <td className="py-2.5 pr-3 text-slate-300">{txn.payment_method}</td>
                      <td className="py-2.5 pr-3 font-medium text-white">
                        {formatCurrency(txn.amount, txn.currency)}
                      </td>
                      <td className="py-2.5 pr-3">
                        <SeverityBadge value={txn.status} />
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-slate-300">
                        {txn.latency_ms.toFixed(1)} ms
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className="text-rose-300">{txn.error_code || "—"}</span>
                        <span className="ml-1.5 text-[11px] text-slate-500">
                          ({txn.scenario})
                        </span>
                      </td>
                      <td className="py-2.5 text-slate-400">
                        {formatDateTime(txn.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="mt-4">
              <EmptyState
                title="No transactions match filter"
                description="Trigger a scenario above to generate synthetic transactions."
              />
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
          <h3 className="text-sm font-semibold text-white">Error Code Breakdown</h3>
          <p className="mt-0.5 text-xs text-slate-400">
            Failure signatures observed across synthetic traffic
          </p>
          <div className="mt-4 h-72">
            {errorChartData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={errorChartData} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis type="number" stroke="#64748b" fontSize={11} />
                  <YAxis type="category" dataKey="code" stroke="#94a3b8" fontSize={10} width={130} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#091124",
                      borderColor: "#1e3a5f",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="count" name="Occurrences" fill="#f43f5e" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <EmptyState
                title="No errors recorded"
                description="Switch to Failure Spike or Service Outage to observe error distributions."
              />
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
