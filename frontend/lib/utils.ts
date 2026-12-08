export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function formatShortTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString(undefined, {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function formatCurrency(amount: number, currency: string): string {
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(2)}`;
  }
}

export const SCENARIO_LABELS: Record<string, { label: string; description: string }> = {
  normal: {
    label: "Normal Operations",
    description: "Healthy baseline traffic (~98.5% success, low latency)",
  },
  failure_spike: {
    label: "Payment Failure Spike",
    description: "DB pool saturation causing 15-24% failures & timeouts",
  },
  high_latency: {
    label: "High Transaction Latency",
    description: "Elevated tail latency (800ms-2400ms P95)",
  },
  service_outage: {
    label: "Payment Service Outage",
    description: "Severe processor degradation & worker crashes",
  },
  upstream_failure: {
    label: "Upstream Dependency Failure",
    description: "Clearing switch HTTP 503 & upstream timeouts",
  },
};
