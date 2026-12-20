"use client";

import React, { useState } from "react";
import { Bot, Check, Copy, Play, ShieldCheck } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { SeverityBadge } from "@/components/SeverityBadge";
import { getGatewayBaseUrl, paypulseApi } from "@/services/api";

interface ToolSpec {
  name: string;
  mode: "READ_ONLY" | "GUARDED_ACTION";
  description: string;
  run: () => Promise<unknown>;
}

const TOOLS: ToolSpec[] = [
  {
    name: "get_payment_statistics",
    mode: "READ_ONLY",
    description: "Fetch live synthetic payment totals, success rate, avg/P95 latency, and error breakdown.",
    run: () => paypulseApi.getPaymentStats(),
  },
  {
    name: "get_slo_status",
    mode: "READ_ONLY",
    description: "Fetch live SLO compliance, error budget remaining %, burn rate, and deployment freeze flag.",
    run: () => paypulseApi.getSLOStatus(),
  },
  {
    name: "get_db_diagnostics",
    mode: "READ_ONLY",
    description: "Inspect PostgreSQL connection pool saturation, idle sessions, lock waits, and slow queries.",
    run: () => paypulseApi.getDBDiagnostics(),
  },
  {
    name: "get_deployments",
    mode: "READ_ONLY",
    description: "Retrieve active service version and recent deploy/rollback timeline.",
    run: () => paypulseApi.getDeployments(),
  },
  {
    name: "get_infrastructure_health",
    mode: "READ_ONLY",
    description: "Fetch health classification and resource saturation per tracked service.",
    run: () => paypulseApi.getTelemetryServices(),
  },
  {
    name: "get_ai_anomalies_and_rca",
    mode: "READ_ONLY",
    description: "Retrieve latest Scikit-learn IsolationForest anomalies, confidence, and evidence.",
    run: () => paypulseApi.getAIInsights(true, 10),
  },
  {
    name: "list_incidents",
    mode: "READ_ONLY",
    description: "List active and resolved incidents with timeline and approval audit status.",
    run: () => paypulseApi.getIncidents({ limit: 10 }),
  },
  {
    name: "run_synthetic_scenario (failure_spike)",
    mode: "GUARDED_ACTION",
    description: "Inject synthetic DB saturation failure spike for live GameDay testing.",
    run: () => paypulseApi.activateScenario("failure_spike", 20),
  },
  {
    name: "drain_db_pool",
    mode: "GUARDED_ACTION",
    description: "Drain stuck idle-in-transaction DB sessions and restore healthy pool utilization.",
    run: () => paypulseApi.drainDBPool(),
  },
  {
    name: "rollback_deployment",
    mode: "GUARDED_ACTION",
    description: "Roll back payment-service to its previous stable version and restore normal traffic.",
    run: () => paypulseApi.rollbackDeployment(),
  },
];

export default function MCPAgentHubPage() {
  const [selectedTool, setSelectedTool] = useState<string>(TOOLS[0].name);
  const [output, setOutput] = useState<string>("");
  const [running, setRunning] = useState(false);
  const [copied, setCopied] = useState(false);

  const gatewayUrl = typeof window !== "undefined" ? getGatewayBaseUrl() : "http://localhost:8080";
  const mcpConfig = JSON.stringify(
    {
      mcpServers: {
        "paypulse-ai": {
          command: "python3",
          args: ["services/mcp-server/app/server.py"],
          env: {
            PAYPULSE_GATEWAY_URL: gatewayUrl,
          },
        },
      },
    },
    null,
    2
  );

  async function executeTool(tool: ToolSpec) {
    setSelectedTool(tool.name);
    setRunning(true);
    setOutput("");
    try {
      const res = await tool.run();
      setOutput(JSON.stringify(res, null, 2));
    } catch (err) {
      setOutput(
        JSON.stringify(
          { error: err instanceof Error ? err.message : "MCP tool call failed" },
          null,
          2
        )
      );
    } finally {
      setRunning(false);
    }
  }

  function handleCopy() {
    void navigator.clipboard.writeText(mcpConfig);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <AppShell
      title="MCP Agent Hub (Model Context Protocol)"
      subtitle="Agent-native SRE interface exposing PayPulse AI tools safely through the Nginx API Gateway"
    >
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-cyan-500/30 bg-cyan-950/20 px-4 py-3 text-xs text-cyan-200">
        <ShieldCheck className="h-4 w-4 shrink-0 text-cyan-400" />
        <span>
          <strong>Safety Guarantee:</strong> All MCP tools route exclusively through{" "}
          <span className="font-mono">{gatewayUrl}</span> — zero direct DB access, zero shell execution, and human approval required for incident remediation.
        </span>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="space-y-2.5 rounded-xl border border-slate-800/80 bg-navy-900/80 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Bot className="h-4 w-4 text-cyan-400" />
            Interactive MCP Tool Catalog ({TOOLS.length} tools)
          </h2>
          <p className="text-xs text-slate-400">
            Click <strong>Run</strong> to invoke any MCP tool live against your PayPulse AI Gateway.
          </p>

          <div className="mt-3 space-y-2">
            {TOOLS.map((tool) => (
              <div
                key={tool.name}
                className={`flex items-start justify-between gap-3 rounded-lg border p-3 ${
                  selectedTool === tool.name
                    ? "border-cyan-500/60 bg-cyan-500/10"
                    : "border-slate-800 bg-navy-950/60"
                }`}
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-cyan-300">
                      {tool.name}
                    </span>
                    <SeverityBadge value={tool.mode === "READ_ONLY" ? "INFO" : "WARNING"} />
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">{tool.description}</p>
                </div>
                <button
                  type="button"
                  disabled={running}
                  onClick={() => void executeTool(tool)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-2.5 py-1 text-[11px] font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
                >
                  <Play className="h-3 w-3" />
                  Run
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-5">
          <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-5">
            <h3 className="text-sm font-semibold text-white">
              Live Tool Response: <span className="font-mono text-cyan-400">{selectedTool}</span>
            </h3>
            <pre className="mt-3 max-h-80 overflow-auto rounded-lg border border-slate-800 bg-navy-950 p-4 font-mono text-xs text-slate-200">
              {running ? "Executing MCP tool via API Gateway..." : output || "Click 'Run' on any tool on the left to inspect its live JSON output."}
            </pre>
          </div>

          <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">
                Connect Antigravity / Claude / Cursor (`mcp_config.json`)
              </h3>
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-navy-950 px-2.5 py-1 text-xs text-slate-200 hover:border-cyan-500/50"
              >
                {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? "Copied" : "Copy"}
              </button>
            </div>
            <pre className="mt-3 overflow-x-auto rounded-lg border border-slate-800 bg-navy-950 p-4 font-mono text-xs text-cyan-200">
              {mcpConfig}
            </pre>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
