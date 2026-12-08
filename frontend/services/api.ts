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
  process.env.NEXT_PUBLIC_API_GATEWAY_URL || "http://localhost:8080";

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

  // Telemetry Service via Nginx Gateway (/api/telemetry/*)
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
