"use client";

import React from "react";
import type { LucideIcon } from "lucide-react";

interface KpiCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon: LucideIcon;
  accent?: "blue" | "cyan" | "emerald" | "rose" | "amber";
}

const ACCENT_MAP = {
  blue: "from-blue-500/20 to-blue-600/5 border-blue-500/30 text-blue-400",
  cyan: "from-cyan-500/20 to-cyan-600/5 border-cyan-500/30 text-cyan-400",
  emerald: "from-emerald-500/20 to-emerald-600/5 border-emerald-500/30 text-emerald-400",
  rose: "from-rose-500/20 to-rose-600/5 border-rose-500/30 text-rose-400",
  amber: "from-amber-500/20 to-amber-600/5 border-amber-500/30 text-amber-400",
};

export function KpiCard({
  title,
  value,
  subtitle,
  icon: Icon,
  accent = "cyan",
}: KpiCardProps) {
  const accentStyle = ACCENT_MAP[accent];
  return (
    <div className="rounded-xl border border-slate-800/80 bg-navy-900/80 p-4 shadow-lg shadow-black/20 backdrop-blur">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
            {title}
          </p>
          <p className="mt-2 text-2xl font-bold tracking-tight text-white">
            {value}
          </p>
          {subtitle && (
            <p className="mt-1 text-xs text-slate-400">{subtitle}</p>
          )}
        </div>
        <div
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border bg-gradient-to-br ${accentStyle}`}
        >
          <Icon className="h-5 w-5" />
        </div>
      </div>
    </div>
  );
}
