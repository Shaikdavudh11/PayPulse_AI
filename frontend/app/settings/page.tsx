"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, RotateCcw, Save, Wifi } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { getGatewayBaseUrl, getOperatorName, paypulseApi } from "@/services/api";

export default function SettingsPage() {
  const [gatewayUrl, setGatewayUrl] = useState("http://localhost:8080");
  const [operatorName, setOperatorName] = useState("sre-guardian");
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [probeResult, setProbeResult] = useState<Record<string, string> | null>(null);
  const [probing, setProbing] = useState(false);

  useEffect(() => {
    setGatewayUrl(getGatewayBaseUrl());
    setOperatorName(getOperatorName());
  }, []);

  function handleSave(e: React.FormEvent) {
    e.preventDefault();
    window.localStorage.setItem("paypulse_gateway_url", gatewayUrl.trim());
    window.localStorage.setItem("paypulse_operator_name", operatorName.trim() || "sre-guardian");
    setSavedNotice("Settings saved in browser preferences.");
  }

  function handleReset() {
    window.localStorage.removeItem("paypulse_gateway_url");
    window.localStorage.removeItem("paypulse_operator_name");
    setGatewayUrl(getGatewayBaseUrl());
    setOperatorName(getOperatorName());
    setSavedNotice("Reset to environment defaults.");
  }

  async function testConnectivity() {
    setProbing(true);
    const checks: Record<string, string> = {};
    try {
      await paypulseApi.getSimulatorStatus();
      checks["Payment Service (/api/payments/*)"] = "Connected";
    } catch (e) {
      checks["Payment Service (/api/payments/*)"] = e instanceof Error ? e.message : "Failed";
    }
    try {
      await paypulseApi.getTelemetryServices();
      checks["Telemetry Service (/api/telemetry/*)"] = "Connected";
    } catch (e) {
      checks["Telemetry Service (/api/telemetry/*)"] = e instanceof Error ? e.message : "Failed";
    }
    try {
      await paypulseApi.getAIInsights(false, 1);
      checks["AI Engine (/api/ai/*)"] = "Connected";
    } catch (e) {
      checks["AI Engine (/api/ai/*)"] = e instanceof Error ? e.message : "Failed";
    }
    try {
      await paypulseApi.getIncidents({ limit: 1 });
      checks["Incident Service (/api/incidents/*)"] = "Connected";
    } catch (e) {
      checks["Incident Service (/api/incidents/*)"] = e instanceof Error ? e.message : "Failed";
    }
    setProbeResult(checks);
    setProbing(false);
  }

  return (
    <AppShell
      title="Platform Settings"
      subtitle="API Gateway endpoint configuration, SRE operator identity, and live service connectivity check"
    >
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <form
          onSubmit={handleSave}
          className="space-y-4 rounded-xl border border-slate-800/80 bg-navy-900/80 p-5"
        >
          <h2 className="text-sm font-semibold text-white">Operator & Gateway Configuration</h2>
          <div>
            <label className="block text-xs font-medium text-slate-300">
              Nginx API Gateway Base URL
            </label>
            <input
              type="url"
              value={gatewayUrl}
              onChange={(e) => setGatewayUrl(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 font-mono text-xs text-white focus:border-cyan-500 focus:outline-none"
              placeholder="http://localhost:8080"
            />
            <p className="mt-1 text-[11px] text-slate-500">
              Frontend communicates exclusively through the Nginx API Gateway.
            </p>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300">
              SRE Operator Identity (Approval Audit Trail)
            </label>
            <input
              type="text"
              value={operatorName}
              onChange={(e) => setOperatorName(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs text-white focus:border-cyan-500 focus:outline-none"
              placeholder="sre-guardian"
            />
          </div>

          <div className="flex flex-wrap gap-2 pt-2">
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-blue-600 to-cyan-600 px-4 py-2 text-xs font-semibold text-white hover:from-blue-500 hover:to-cyan-500"
            >
              <Save className="h-3.5 w-3.5" />
              Save Settings
            </button>
            <button
              type="button"
              onClick={handleReset}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-navy-950 px-4 py-2 text-xs font-medium text-slate-300 hover:text-white"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Default
            </button>
          </div>

          {savedNotice && (
            <p className="flex items-center gap-1.5 text-xs text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" />
              {savedNotice}
            </p>
          )}
        </form>

        <div className="space-y-4 rounded-xl border border-slate-800/80 bg-navy-900/80 p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Gateway Route Diagnostics</h2>
            <button
              type="button"
              disabled={probing}
              onClick={testConnectivity}
              className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
            >
              <Wifi className="h-3.5 w-3.5" />
              {probing ? "Probing..." : "Test Gateway Routes"}
            </button>
          </div>
          <p className="text-xs text-slate-400">
            Verifies live connectivity from the browser through Nginx to all 4 backend microservices.
          </p>

          {probeResult && (
            <div className="space-y-2 pt-2">
              {Object.entries(probeResult).map(([label, status]) => (
                <div
                  key={label}
                  className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/70 px-3 py-2 text-xs"
                >
                  <span className="font-mono text-slate-300">{label}</span>
                  <span
                    className={
                      status === "Connected"
                        ? "font-semibold text-emerald-400"
                        : "text-rose-400"
                    }
                  >
                    {status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
