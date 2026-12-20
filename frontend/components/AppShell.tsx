"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  AlertOctagon,
  BrainCircuit,
  Bot,
  CreditCard,
  Database,
  FileBarChart2,
  Flame,
  GitBranch,
  LayoutDashboard,
  RefreshCw,
  Server,
  Settings,
  ShieldCheck,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/payments", label: "Payment Monitoring", icon: CreditCard },
  { href: "/slo", label: "SLO & Error Budget", icon: Flame },
  { href: "/deployments", label: "Deployments", icon: GitBranch },
  { href: "/db-inspector", label: "DB Inspector", icon: Database },
  { href: "/ai-intelligence", label: "AI Intelligence", icon: BrainCircuit },
  { href: "/incidents", label: "Incidents", icon: AlertOctagon },
  { href: "/infrastructure", label: "Infrastructure", icon: Server },
  { href: "/mcp", label: "MCP Agent Hub", icon: Bot },
  { href: "/reports", label: "Reports", icon: FileBarChart2 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({
  title,
  subtitle,
  onRefresh,
  refreshing = false,
  lastUpdated,
  children,
}: {
  title: string;
  subtitle: string;
  onRefresh?: () => void;
  refreshing?: boolean;
  lastUpdated?: Date | null;
  children: React.ReactNode;
}) {
  const pathname = usePathname();

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      {/* Sidebar */}
      <aside className="w-full shrink-0 border-b border-slate-800/80 bg-navy-950/95 lg:w-64 lg:border-b-0 lg:border-r">
        <div className="flex items-center gap-3 border-b border-slate-800/80 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-cyan-400 text-navy-950 shadow-lg shadow-cyan-500/20">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight text-white">PayPulse AI</p>
            <p className="text-[11px] text-cyan-400">SRE Guardians</p>
          </div>
        </div>

        <nav className="flex gap-1 overflow-x-auto p-3 lg:flex-col">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              pathname === item.href ||
              (item.href === "/dashboard" && pathname === "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex shrink-0 items-center gap-3 rounded-lg px-3 py-2.5 text-xs font-medium transition ${
                  active
                    ? "bg-gradient-to-r from-blue-600/25 to-cyan-500/15 text-cyan-300 ring-1 ring-cyan-500/40"
                    : "text-slate-400 hover:bg-navy-900 hover:text-slate-100"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="hidden px-4 py-4 lg:block">
          <div className="rounded-xl border border-slate-800/90 bg-navy-900/70 p-3 text-[11px] text-slate-400">
            <div className="flex items-center gap-1.5 font-semibold text-emerald-400">
              <ShieldCheck className="h-3.5 w-3.5" />
              Synthetic Mode Active
            </div>
            <p className="mt-1 leading-relaxed">
              Detect Early. Diagnose Faster. Keep Payments Running.
            </p>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 overflow-x-hidden">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800/80 bg-navy-900/50 px-6 py-4 backdrop-blur">
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white">{title}</h1>
            <p className="text-xs text-slate-400">{subtitle}</p>
          </div>
          <div className="flex items-center gap-3">
            {lastUpdated && (
              <span className="text-[11px] text-slate-500">
                Updated {lastUpdated.toLocaleTimeString()}
              </span>
            )}
            {onRefresh && (
              <button
                type="button"
                onClick={onRefresh}
                disabled={refreshing}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-navy-850 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/50 hover:text-white disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin text-cyan-400" : ""}`} />
                Refresh
              </button>
            )}
          </div>
        </header>

        <main className="mx-auto max-w-7xl space-y-6 p-6">{children}</main>
      </div>
    </div>
  );
}
