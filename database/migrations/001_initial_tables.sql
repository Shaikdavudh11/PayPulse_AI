-- ============================================================================
-- PayPulse AI — Migration 001: Initial Tables & Indexes
-- ============================================================================

-- 1. Payment Service Schema (`payments`)
CREATE TABLE IF NOT EXISTS payments.payment_transactions (
    id SERIAL PRIMARY KEY,
    transaction_ref VARCHAR(64) NOT NULL UNIQUE,
    amount DOUBLE PRECISION NOT NULL,
    currency VARCHAR(8) NOT NULL DEFAULT 'INR',
    payment_method VARCHAR(32) NOT NULL,
    status VARCHAR(16) NOT NULL,
    error_code VARCHAR(64),
    latency_ms DOUBLE PRECISION NOT NULL,
    scenario VARCHAR(32) NOT NULL,
    merchant_category VARCHAR(64) NOT NULL,
    upstream_dependency VARCHAR(64),
    correlation_id VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_payments_created_at ON payments.payment_transactions (created_at);
CREATE INDEX IF NOT EXISTS ix_payments_status ON payments.payment_transactions (status);
CREATE INDEX IF NOT EXISTS ix_payments_scenario ON payments.payment_transactions (scenario);
ALTER TABLE payments.payment_transactions OWNER TO paypulse_payment;

-- 2. Telemetry Service Schema (`telemetry`)
CREATE TABLE IF NOT EXISTS telemetry.telemetry_events (
    id SERIAL PRIMARY KEY,
    event_id VARCHAR(64) NOT NULL UNIQUE,
    idempotency_key VARCHAR(128) UNIQUE,
    event_type VARCHAR(64) NOT NULL,
    service_name VARCHAR(64) NOT NULL,
    category VARCHAR(32) NOT NULL,
    severity VARCHAR(16) NOT NULL DEFAULT 'INFO',
    message TEXT,
    correlation_id VARCHAR(128) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    tags JSONB NOT NULL DEFAULT '{}'::jsonb,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_telemetry_events_timestamp ON telemetry.telemetry_events (timestamp);
CREATE INDEX IF NOT EXISTS ix_telemetry_events_service ON telemetry.telemetry_events (service_name);
CREATE INDEX IF NOT EXISTS ix_telemetry_events_category ON telemetry.telemetry_events (category);
CREATE INDEX IF NOT EXISTS ix_telemetry_events_severity ON telemetry.telemetry_events (severity);
CREATE INDEX IF NOT EXISTS ix_telemetry_events_corr ON telemetry.telemetry_events (correlation_id);
ALTER TABLE telemetry.telemetry_events OWNER TO paypulse_telemetry;

CREATE TABLE IF NOT EXISTS telemetry.telemetry_metrics (
    id SERIAL PRIMARY KEY,
    service_name VARCHAR(64) NOT NULL,
    correlation_id VARCHAR(128) NOT NULL,
    scenario VARCHAR(32),
    failure_rate DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    avg_latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    p95_latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    timeout_rate DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    error_rate DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    db_connection_utilization DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    cpu_utilization DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    memory_utilization DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    availability DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    transaction_volume INTEGER NOT NULL DEFAULT 0,
    tags JSONB NOT NULL DEFAULT '{}'::jsonb,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_telemetry_metrics_timestamp ON telemetry.telemetry_metrics (timestamp);
CREATE INDEX IF NOT EXISTS ix_telemetry_metrics_service ON telemetry.telemetry_metrics (service_name);
ALTER TABLE telemetry.telemetry_metrics OWNER TO paypulse_telemetry;

-- 3. AI Engine Schema (`ai_engine`)
CREATE TABLE IF NOT EXISTS ai_engine.ai_insights (
    id SERIAL PRIMARY KEY,
    analysis_id VARCHAR(64) NOT NULL UNIQUE,
    service_name VARCHAR(64) NOT NULL,
    correlation_id VARCHAR(128) NOT NULL,
    anomaly_detected BOOLEAN NOT NULL,
    anomaly_score DOUBLE PRECISION NOT NULL,
    severity VARCHAR(16) NOT NULL,
    analysis_mode VARCHAR(64) NOT NULL,
    probable_root_cause TEXT NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    rca_output JSONB NOT NULL,
    anomaly_details JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_ai_insights_created_at ON ai_engine.ai_insights (created_at);
CREATE INDEX IF NOT EXISTS ix_ai_insights_service ON ai_engine.ai_insights (service_name);
CREATE INDEX IF NOT EXISTS ix_ai_insights_corr ON ai_engine.ai_insights (correlation_id);
ALTER TABLE ai_engine.ai_insights OWNER TO paypulse_ai;

-- 4. Incident Management Schema (`incidents`)
CREATE TABLE IF NOT EXISTS incidents.incidents (
    id SERIAL PRIMARY KEY,
    incident_id VARCHAR(64) NOT NULL UNIQUE,
    idempotency_key VARCHAR(128),
    title VARCHAR(256) NOT NULL,
    severity VARCHAR(16) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'DETECTED',
    affected_services JSONB NOT NULL DEFAULT '[]'::jsonb,
    probable_root_cause TEXT,
    supporting_evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
    ai_recommendations JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence DOUBLE PRECISION,
    business_impact TEXT,
    simulated_remediation_action VARCHAR(128),
    ai_analysis_id VARCHAR(64),
    correlation_id VARCHAR(128) NOT NULL,
    approved_by VARCHAR(128),
    approval_comment TEXT,
    approved_at TIMESTAMPTZ,
    remediation_details JSONB,
    resolution_notes TEXT,
    timeline JSONB NOT NULL DEFAULT '[]'::jsonb,
    detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_incidents_status ON incidents.incidents (status);
CREATE INDEX IF NOT EXISTS ix_incidents_severity ON incidents.incidents (severity);
CREATE INDEX IF NOT EXISTS ix_incidents_detected_at ON incidents.incidents (detected_at);
CREATE INDEX IF NOT EXISTS ix_incidents_idem ON incidents.incidents (idempotency_key);
ALTER TABLE incidents.incidents OWNER TO paypulse_incident;
