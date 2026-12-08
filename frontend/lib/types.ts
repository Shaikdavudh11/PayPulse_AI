export type TransactionStatus = "SUCCESS" | "FAILED" | "PENDING" | "TIMEOUT";
export type PaymentScenario =
  | "normal"
  | "failure_spike"
  | "high_latency"
  | "service_outage"
  | "upstream_failure";

export interface PaymentTransaction {
  id: number;
  transaction_ref: string;
  amount: number;
  currency: string;
  payment_method: string;
  status: TransactionStatus;
  error_code: string | null;
  latency_ms: number;
  scenario: PaymentScenario;
  merchant_category: string;
  upstream_dependency: string | null;
  correlation_id: string;
  created_at: string;
}

export interface PaymentListResponse {
  items: PaymentTransaction[];
  total: number;
  limit: number;
  offset: number;
}

export interface PaymentStatistics {
  total_transactions: number;
  successful_transactions: number;
  failed_transactions: number;
  pending_transactions: number;
  timeout_transactions: number;
  success_rate: number;
  failure_rate: number;
  timeout_rate: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  active_scenario: PaymentScenario;
  status_breakdown: Record<string, number>;
  error_breakdown: Record<string, number>;
  window_minutes: number | null;
  generated_at: string;
}

export interface SimulatorStatus {
  running: boolean;
  active_scenario: PaymentScenario;
  seed: number;
  rps: number;
  total_generated: number;
  last_batch_generated: number;
  started_at: string | null;
  last_tick_at: string | null;
}

export interface TelemetryMetric {
  id: number;
  service_name: string;
  correlation_id: string;
  scenario: string | null;
  failure_rate: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  timeout_rate: number;
  error_rate: number;
  db_connection_utilization: number;
  cpu_utilization: number;
  memory_utilization: number;
  availability: number;
  transaction_volume: number;
  tags: Record<string, string>;
  timestamp: string;
}

export interface TelemetryMetricsResponse {
  items: TelemetryMetric[];
  total: number;
  aggregated_summary: {
    count: number;
    avg_failure_rate: number;
    avg_latency_ms: number;
    max_p95_latency_ms: number;
    avg_db_utilization: number;
    min_availability: number;
    total_volume: number;
  };
}

export interface ServiceHealthItem {
  service_name: string;
  status: "HEALTHY" | "DEGRADED" | "CRITICAL";
  availability: number;
  failure_rate: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  db_connection_utilization: number;
  cpu_utilization: number;
  memory_utilization: number;
  last_seen: string;
  active_scenario: string | null;
}

export interface ServiceHealthResponse {
  services: ServiceHealthItem[];
  total_services: number;
  generated_at: string;
}

export interface TelemetryEvent {
  id: number;
  event_id: string;
  event_type: string;
  service_name: string;
  category: string;
  severity: string;
  message: string | null;
  correlation_id: string;
  payload: Record<string, unknown>;
  tags: Record<string, unknown>;
  timestamp: string;
}

export interface TelemetryEventListResponse {
  items: TelemetryEvent[];
  total: number;
  limit: number;
  offset: number;
}

export interface AIRCAOutput {
  incident_summary: string;
  probable_root_cause: string;
  supporting_evidence: string[];
  alternative_causes: string[];
  confidence: number;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  affected_services: string[];
  recommended_actions: string[];
  business_impact: string;
}

export interface AIInsight {
  id: number;
  analysis_id: string;
  service_name: string;
  correlation_id: string;
  anomaly_detected: boolean;
  anomaly_score: number;
  severity: string;
  analysis_mode: string;
  probable_root_cause: string;
  confidence: number;
  rca_output: AIRCAOutput;
  anomaly_details: {
    max_z_score: number;
    ml_isolation_score: number;
    breached_metrics: string[];
  };
  created_at: string;
}

export interface AIInsightsListResponse {
  items: AIInsight[];
  total: number;
}

export type IncidentStatus =
  | "DETECTED"
  | "INVESTIGATING"
  | "IDENTIFIED"
  | "REMEDIATION_PENDING"
  | "RESOLVED";

export interface IncidentTimelineEntry {
  timestamp: string;
  event: string;
  actor: string;
  details: string;
  correlation_id?: string | null;
}

export interface Incident {
  id: number;
  incident_id: string;
  title: string;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  status: IncidentStatus;
  affected_services: string[];
  probable_root_cause: string | null;
  supporting_evidence: string[];
  ai_recommendations: string[];
  confidence: number | null;
  business_impact: string | null;
  simulated_remediation_action: string | null;
  correlation_id: string;
  approved_by: string | null;
  approval_comment: string | null;
  approved_at: string | null;
  remediation_details: {
    action?: string;
    payment_service_restored?: boolean;
    verified?: boolean;
    telemetry_status?: string;
    summary?: string;
  } | null;
  resolution_notes: string | null;
  timeline: IncidentTimelineEntry[];
  detected_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface IncidentListResponse {
  items: Incident[];
  total: number;
  active_count: number;
  critical_count: number;
}

export interface IncidentReport {
  incident_id: string;
  title: string;
  severity: string;
  status: string;
  detected_at: string;
  resolved_at: string | null;
  mttr_seconds: number | null;
  affected_services: string[];
  probable_root_cause: string | null;
  confidence: number | null;
  supporting_evidence: string[];
  ai_recommendations: string[];
  approval_audit: {
    approved: boolean;
    approved_by: string | null;
    approval_comment: string | null;
    approved_at: string | null;
  };
  remediation_summary: Record<string, unknown> | null;
  recovery_verified: boolean;
  timeline: IncidentTimelineEntry[];
  markdown_report: string;
  generated_at: string;
}
