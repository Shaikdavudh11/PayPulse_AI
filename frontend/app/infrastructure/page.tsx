"use client";

import React, { useCallback } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { AppShell } from "@/components/AppShell";
import { SeverityBadge } from "@/components/SeverityBadge";
import { EmptyState, ErrorBanner, LoadingState } from "@/components/StatusViews";
import { usePollingQuery } from "@/hooks/usePollingQuery";
import { formatDateTime, formatShortTime } from "@/lib/utils";
import { paypulseApi } from "@/services/api";

export default function InfrastructurePage() {
  const fetcher = useCallback(async () => {
    const [services, metrics, events] = await Promise.all([
      paypulseApi.getTelemetryServices(),
      paypulseApi.getTelemetryMetrics(undefined, 60, 40),
      paypulseApi.getTelemetryEvents({ limit: 25 }),
    ]);
    return { services, metrics, events };
  }, []);

  const { data, loading, refreshing, error, lastUpdated, refresh } = usePollingQuery(
    fetcher,
    5000
  );

  const saturationSeries = (data?.metrics.items || [])
    .slice()
    .reverse()
    .map((m) => ({
      time: formatShortTime(m.timestamp),
      dbPct: Math.round(m.db_connection_utilization * 100),
      cpuPct: Math.round(m.cpu_utilization * 100),
      memPct: Math.round(m.memory_utilization * 100),
    }));

  return (
    <AppShell
      title="Infrastructure & Telemetry Health"
      subtitle="Live service availability, database connection pool saturation, and normalized telemetry stream"
      onRefresh={refresh}
      refreshing={refreshing}
      lastUpdated={lastUpdated}
    >
      {error && <ErrorBanner message={error} onRetry={refresh} />}

      {loading && !data ? (
        <LoadingState label="Loading infrastructure health..." />
      ) : data ? (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {data.services.services.length === 0 ? (
              <div className="md:col-span-2 lg:col-span-3">
                <EmptyState
                  title="No service telemetry ingested yet"
                  description="Emit synthetic payment traffic from Overview to populate service saturation metrics."
                />
              </div>
            ) : (
              data.services.services.map((svc) => (
                <div
                  key={svc.service_name}
                  className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4"
                >
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-bold text-white">{svc.service_name}</h3>
                    <SeverityBadge value={svc.status} />
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">
                    Scenario: {svc.active_scenario || "normal"} · Last seen{" "}
                    {formatDateTime(svc.last_seen)}
                  </p>
                  <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg bg-navy-950/70 p-2.5">
                      <span className="text-slate-400">Availability</span>
                      <p className="mt-0.5 font-mono text-sm font-semibold text-white">
                        {(svc.availability * 100).toFixed(1)}%
                      </p>
                    </div>
                    <div className="rounded-lg bg-navy-950/70 p-2.5">
                      <span className="text-slate-400">DB Pool Util</span>
                      <p
                        className={`mt-0.5 font-mono text-sm font-semibold ${
                          svc.db_connection_utilization >= 0.85
                            ? "text-rose-400"
                            : "text-cyan-300"
                        }`}
                      >
                        {(svc.db_connection_utilization * 100).toFixed(0)}%
                      </p>
                    </div>
                    <div className="rounded-lg bg-navy-950/70 p-2.5">
                      <span className="text-slate-400">CPU / Memory</span>
                      <p className="mt-0.5 font-mono text-sm font-semibold text-slate-200">
                        {(svc.cpu_utilization * 100).toFixed(0)}% /{" "}
                        {(svc.memory_utilization * 100).toFixed(0)}%
                      </p>
                    </div>
                    <div className="rounded-lg bg-navy-950/70 p-2.5">
                      <span className="text-slate-400">P95 Latency</span>
                      <p className="mt-0.5 font-mono text-sm font-semibold text-slate-200">
                        {svc.p95_latency_ms.toFixed(0)} ms
                      </p>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
            <h3 className="text-sm font-semibold text-white">
              Resource Utilization History (%)
            </h3>
            <div className="mt-4 h-64">
              {saturationSeries.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={saturationSeries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                    <YAxis stroke="#64748b" fontSize={11} domain={[0, 100]} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#091124",
                        borderColor: "#1e3a5f",
                        borderRadius: 8,
                        fontSize: 12,
                      }}
                    />
                    <Line type="monotone" dataKey="dbPct" name="DB Pool %" stroke="#f43f5e" dot={false} />
                    <Line type="monotone" dataKey="cpuPct" name="CPU %" stroke="#06b6d4" dot={false} />
                    <Line type="monotone" dataKey="memPct" name="Memory %" stroke="#3b82f6" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <EmptyState
                  title="No historical metrics yet"
                  description="Metrics appear automatically as synthetic payment batches are processed."
                />
              )}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
            <h3 className="text-sm font-semibold text-white">
              Normalized Telemetry Events ({data.events.total})
            </h3>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                    <th className="pb-2 pr-3">Service</th>
                    <th className="pb-2 pr-3">Category</th>
                    <th className="pb-2 pr-3">Severity</th>
                    <th className="pb-2 pr-3">Message</th>
                    <th className="pb-2 pr-3">Correlation ID</th>
                    <th className="pb-2">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {data.events.items.map((ev) => (
                    <tr key={ev.event_id}>
                      <td className="py-2 pr-3 font-medium text-white">{ev.service_name}</td>
                      <td className="py-2 pr-3 text-slate-300">{ev.category}</td>
                      <td className="py-2 pr-3">
                        <SeverityBadge value={ev.severity} />
                      </td>
                      <td className="py-2 pr-3 text-slate-300">{ev.message || ev.event_type}</td>
                      <td className="py-2 pr-3 font-mono text-cyan-300">{ev.correlation_id}</td>
                      <td className="py-2 text-slate-400">{formatDateTime(ev.timestamp)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : null}
    </AppShell>
  );
}
