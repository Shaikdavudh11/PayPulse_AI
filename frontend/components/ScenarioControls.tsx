"use client";

import React, { useState } from "react";
import { Play, Square, Zap } from "lucide-react";
import type { PaymentScenario, SimulatorStatus } from "@/lib/types";
import { SCENARIO_LABELS } from "@/lib/utils";
import { paypulseApi } from "@/services/api";

const SCENARIOS: PaymentScenario[] = [
  "normal",
  "failure_spike",
  "high_latency",
  "service_outage",
  "upstream_failure",
];

export function ScenarioControls({
  status,
  onUpdated,
}: {
  status: SimulatorStatus | null;
  onUpdated: () => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  async function triggerScenario(scenario: PaymentScenario) {
    setBusy(scenario);
    setFeedback(null);
    try {
      await paypulseApi.activateScenario(scenario, 25);
      setFeedback(`Activated "${SCENARIO_LABELS[scenario].label}" (25 synthetic txns emitted).`);
      onUpdated();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Failed to switch scenario");
    } finally {
      setBusy(null);
    }
  }

  async function toggleSimulator() {
    setBusy("toggle");
    setFeedback(null);
    try {
      if (status?.running) {
        await paypulseApi.stopSimulator();
        setFeedback("Synthetic traffic simulator stopped.");
      } else {
        await paypulseApi.startSimulator(3);
        setFeedback("Synthetic traffic simulator started (3 RPS).");
      }
      onUpdated();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Simulator toggle failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Zap className="h-4 w-4 text-cyan-400" />
            Interactive Synthetic Payment Scenarios
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Active Scenario:{" "}
            <span className="font-semibold text-cyan-300">
              {status?.active_scenario || "normal"}
            </span>{" "}
            · Stream:{" "}
            <span className={status?.running ? "text-emerald-400" : "text-slate-400"}>
              {status?.running ? `Running (${status.rps} RPS)` : "Paused"}
            </span>
          </p>
        </div>

        <button
          type="button"
          disabled={busy !== null}
          onClick={toggleSimulator}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
            status?.running
              ? "border border-rose-500/40 bg-rose-500/15 text-rose-200 hover:bg-rose-500/25"
              : "border border-emerald-500/40 bg-emerald-500/15 text-emerald-200 hover:bg-emerald-500/25"
          } disabled:opacity-50`}
        >
          {status?.running ? (
            <>
              <Square className="h-3.5 w-3.5" />
              Stop Stream
            </>
          ) : (
            <>
              <Play className="h-3.5 w-3.5" />
              Start Stream
            </>
          )}
        </button>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
        {SCENARIOS.map((scen) => {
          const active = status?.active_scenario === scen;
          const meta = SCENARIO_LABELS[scen];
          return (
            <button
              key={scen}
              type="button"
              disabled={busy !== null}
              onClick={() => triggerScenario(scen)}
              className={`rounded-lg border p-2.5 text-left transition disabled:opacity-50 ${
                active
                  ? "border-cyan-400/70 bg-cyan-500/15 text-white shadow-sm shadow-cyan-500/20"
                  : "border-slate-800 bg-navy-950/60 text-slate-300 hover:border-blue-500/50 hover:bg-navy-800/70"
              }`}
            >
              <p className="text-xs font-semibold">{meta.label}</p>
              <p className="mt-0.5 text-[11px] leading-snug text-slate-400">
                {busy === scen ? "Emitting batch..." : meta.description}
              </p>
            </button>
          );
        })}
      </div>

      {feedback && (
        <p className="mt-2.5 text-xs text-cyan-300">{feedback}</p>
      )}
    </div>
  );
}
