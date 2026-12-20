import type {
  AIInsightsListResponse,
  Incident,
  IncidentListResponse,
  IncidentReport,
  PaymentListResponse,
  PaymentScenario,
  PaymentStatistics,
  ServiceHealthResponse,
  SimulatorStatus,
  TelemetryEventListResponse,
  TelemetryMetricsResponse,
} from "@/lib/types";

const DEFAULT_GATEWAY =
  process.env.NEXT_PUBLIC_API_GATEWAY_URL !== undefined
    ? process.env.NEXT_PUBLIC_API_GATEWAY_URL
    : process.env.NODE_ENV === "production"
      ? ""
      : "http://localhost:8080";

export function getGatewayBaseUrl(): string {
  if (typeof window !== "undefined") {
    const saved = window.localStorage.getItem("paypulse_gateway_url");
    if (saved && saved.trim()) {
      return saved.replace(/\/$/, "");
    }
  }
  return DEFAULT_GATEWAY.replace(/\/$/, "");
}

export function getOperatorName(): string {
  if (typeof window !== "undefined") {
    return window.localStorage.getItem("paypulse_operator_name") || "sre-guardian";
  }
  return "sre-guardian";
}

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const baseUrl = getGatewayBaseUrl();
  const correlationId = `ui-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;

  const res = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-Correlation-ID": correlationId,
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });

  if (!res.ok) {
    let message = `Gateway request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.message) message = errBody.message;
    } catch {
      // ignore non-json error bodies
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export const paypulseApi = {
  // Payment Service via Nginx Gateway (/api/payments/*)
  getPaymentStats: (windowMinutes?: number) =>
    apiRequest<PaymentStatistics>(
      windowMinutes
        ? `/api/payments/statistics?window_minutes=${windowMinutes}`
        : "/api/payments/statistics"
    ),
  getPayments: (params?: { status?: string; scenario?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.scenario) qs.set("scenario", params.scenario);
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.offset) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<PaymentListResponse>(`/api/payments${suffix}`);
  },
  getSimulatorStatus: () => apiRequest<SimulatorStatus>("/api/payments/simulator/status"),
  startSimulator: (rps = 3) =>
    apiRequest<SimulatorStatus>("/api/payments/simulator/start", {
      method: "POST",
      body: JSON.stringify({ rps }),
    }),
  stopSimulator: () =>
    apiRequest<SimulatorStatus>("/api/payments/simulator/stop", {
      method: "POST",
    }),
  activateScenario: (scenario: PaymentScenario, immediateBatch = 25) =>
    apiRequest<unknown>(`/api/payments/simulator/scenarios/${scenario}`, {
      method: "POST",
      body: JSON.stringify({ seed: 42, immediate_batch: immediateBatch }),
    }),
  getDeployments: () =>
    apiRequest<{
      active_version: string;
      previous_version: string | null;
      history: Array<{
        version: string;
        commit_sha: string;
        action: string;
        scenario: string;
        status: string;
        notes: string;
        correlation_id?: string;
        timestamp: string;
      }>;
    }>("/api/payments/simulator/deployments"),
  simulateDeploy: (body: {
    version: string;
    commit_sha: string;
    scenario: PaymentScenario;
    notes: string;
  }) =>
    apiRequest<unknown>("/api/payments/simulator/deploy", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  rollbackDeployment: () =>
    apiRequest<unknown>("/api/payments/simulator/rollback", {
      method: "POST",
    }),
  getDBDiagnostics: () =>
    apiRequest<{
      database: string;
      active_scenario: string;
      status: "HEALTHY" | "DEGRADED" | "CRITICAL";
      pool_size: number;
      active_connections: number;
      idle_in_transaction: number;
      waiting_requests: number;
      utilization_pct: number;
      avg_lock_wait_ms: number;
      slow_queries: Array<{
        pid: number;
        state: string;
        duration_ms: number;
        wait_event: string;
        query: string;
      }>;
      generated_at: string;
    }>("/api/payments/db-diagnostics"),
  drainDBPool: () =>
    apiRequest<{ message: string; status: string; new_utilization_pct: number }>(
      "/api/payments/simulator/db/drain",
      { method: "POST" }
    ),

  // Telemetry Service via Nginx Gateway (/api/telemetry/*)
  getSLOStatus: (service = "payment-service", availabilityTarget = 99.5, p95Target = 250) =>
    apiRequest<{
      service_name: string;
      window_minutes: number;
      availability_target_pct: number;
      p95_latency_target_ms: number;
      current_success_rate_pct: number;
      avg_p95_latency_ms: number;
      latency_slo_met: boolean;
      error_budget_consumed_pct: number;
      error_budget_remaining_pct: number;
      burn_rate: number;
      slo_status: "HEALTHY" | "WARNING_BURN" | "CRITICAL_BURN";
      deployment_frozen: boolean;
      sample_count: number;
      recommendation: string;
      history: Array<{
        timestamp: string;
        success_rate_pct: number;
        p95_latency_ms: number;
        burn_rate: number;
        scenario: string | null;
      }>;
      generated_at: string;
    }>(
      `/api/telemetry/slo?service=${encodeURIComponent(service)}&availability_target=${availabilityTarget}&p95_latency_target_ms=${p95Target}`
    ),
  getTelemetryMetrics: (service?: string, windowMinutes = 60, limit = 60) => {
    const qs = new URLSearchParams({
      window_minutes: String(windowMinutes),
      limit: String(limit),
    });
    if (service) qs.set("service", service);
    return apiRequest<TelemetryMetricsResponse>(`/api/telemetry/metrics?${qs.toString()}`);
  },
  getTelemetryServices: () => apiRequest<ServiceHealthResponse>("/api/telemetry/services"),
  getTelemetryEvents: (params?: { category?: string; severity?: string; limit?: number }) => {
    const qs = new URLSearchParams();
    if (params?.category) qs.set("category", params.category);
    if (params?.severity) qs.set("severity", params.severity);
    qs.set("limit", String(params?.limit || 40));
    return apiRequest<TelemetryEventListResponse>(`/api/telemetry/events?${qs.toString()}`);
  },

  // AI Engine via Nginx Gateway (/api/ai/*)
  getAIInsights: (anomalyOnly = false, limit = 40) =>
    apiRequest<AIInsightsListResponse>(
      `/api/ai/insights?anomaly_only=${anomalyOnly}&limit=${limit}`
    ),
  runManualAIAnalysis: (observation: {
    service_name: string;
    failure_rate: number;
    transaction_volume: number;
    avg_latency_ms: number;
    p95_latency_ms: number;
    timeout_rate: number;
    error_rate: number;
    availability: number;
    db_connection_utilization: number;
  }) =>
    apiRequest<unknown>("/api/ai/analyze", {
      method: "POST",
      body: JSON.stringify({
        service_name: observation.service_name,
        current_observation: observation,
      }),
    }),

  // Incident Service via Nginx Gateway (/api/incidents/*)
  getIncidents: (params?: { status?: string; severity?: string; limit?: number }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.severity) qs.set("severity", params.severity);
    qs.set("limit", String(params?.limit || 50));
    return apiRequest<IncidentListResponse>(`/api/incidents?${qs.toString()}`);
  },
  getIncident: (incidentId: string) => apiRequest<Incident>(`/api/incidents/${incidentId}`),
  approveIncident: (incidentId: string, approvedBy: string, comment: string) =>
    apiRequest<Incident>(`/api/incidents/${incidentId}/approve`, {
      method: "POST",
      body: JSON.stringify({ approved_by: approvedBy, comment }),
    }),
  remediateIncident: (incidentId: string, executedBy: string, notes?: string) =>
    apiRequest<Incident>(`/api/incidents/${incidentId}/remediate`, {
      method: "POST",
      body: JSON.stringify({ executed_by: executedBy, notes }),
    }),
  getIncidentReport: (incidentId: string) =>
    apiRequest<IncidentReport>(`/api/incidents/${incidentId}/report`),

  // Health checks via gateway
  checkGatewayHealth: async () => {
    const baseUrl = getGatewayBaseUrl();
    const res = await fetch(`${baseUrl}/health`, { cache: "no-store" });
    return res.ok;
  },
};
