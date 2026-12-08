"use client";

import React from "react";
import { ShieldAlert } from "lucide-react";

const SEVERITY_STYLES: Record<string, string> = {
  CRITICAL: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  HIGH: "bg-orange-500/15 text-orange-300 border-orange-500/40",
  MEDIUM: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  LOW: "bg-sky-500/15 text-sky-300 border-sky-500/40",
  HEALTHY: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  DEGRADED: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  SUCCESS: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  FAILED: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  TIMEOUT: "bg-orange-500/15 text-orange-300 border-orange-500/40",
  PENDING: "bg-slate-500/15 text-slate-300 border-slate-500/40",
  RESOLVED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  IDENTIFIED: "bg-cyan-500/15 text-cyan-300 border-cyan-500/40",
  REMEDIATION_PENDING: "bg-violet-500/15 text-violet-300 border-violet-500/40",
  DETECTED: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  INVESTIGATING: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  ERROR: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  WARNING: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  INFO: "bg-sky-500/15 text-sky-300 border-sky-500/40",
};

export function SeverityBadge({ value }: { value: string }) {
  const normalized = value.toUpperCase();
  const classes =
    SEVERITY_STYLES[normalized] || "bg-slate-700/40 text-slate-200 border-slate-600/50";
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${classes}`}
    >
      {normalized === "CRITICAL" && <ShieldAlert className="h-3 w-3" />}
      {normalized}
    </span>
  );
}
