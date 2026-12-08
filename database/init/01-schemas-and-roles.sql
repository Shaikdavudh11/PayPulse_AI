-- ============================================================================
-- PayPulse AI — Schema-Isolated Roles & Ownership Initialization
-- Each microservice owns exactly one logical schema with least-privilege access.
-- ============================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'paypulse_payment') THEN
        CREATE ROLE paypulse_payment LOGIN PASSWORD 'paypulse_payment_local';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'paypulse_telemetry') THEN
        CREATE ROLE paypulse_telemetry LOGIN PASSWORD 'paypulse_telemetry_local';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'paypulse_ai') THEN
        CREATE ROLE paypulse_ai LOGIN PASSWORD 'paypulse_ai_local';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'paypulse_incident') THEN
        CREATE ROLE paypulse_incident LOGIN PASSWORD 'paypulse_incident_local';
    END IF;
END
$$;

CREATE SCHEMA IF NOT EXISTS payments AUTHORIZATION paypulse_payment;
CREATE SCHEMA IF NOT EXISTS telemetry AUTHORIZATION paypulse_telemetry;
CREATE SCHEMA IF NOT EXISTS ai_engine AUTHORIZATION paypulse_ai;
CREATE SCHEMA IF NOT EXISTS incidents AUTHORIZATION paypulse_incident;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA payments FROM PUBLIC;
REVOKE ALL ON SCHEMA telemetry FROM PUBLIC;
REVOKE ALL ON SCHEMA ai_engine FROM PUBLIC;
REVOKE ALL ON SCHEMA incidents FROM PUBLIC;

GRANT ALL PRIVILEGES ON SCHEMA payments TO paypulse_payment;
GRANT ALL PRIVILEGES ON SCHEMA telemetry TO paypulse_telemetry;
GRANT ALL PRIVILEGES ON SCHEMA ai_engine TO paypulse_ai;
GRANT ALL PRIVILEGES ON SCHEMA incidents TO paypulse_incident;
