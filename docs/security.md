# PayPulse AI — Security Architecture & Controls

## 1. Synthetic-Only Data & Financial Safety Policy
- PayPulse AI operates exclusively in a **synthetic payment simulation environment**.
- No integration with real UPI, NPCI, card networks, or banking rails exists anywhere in the codebase.
- Sensitive financial credentials (UPI PINs, OTPs, CVVs, PAN/card numbers) are **never** collected or stored. `telemetry-service` enforces recursive PII redaction (`[REDACTED]`) during event normalization.

## 2. Container & Runtime Hardening
- **Non-Root Execution:** Every application and infrastructure container (`frontend`, `payment-service`, `telemetry-service`, `ai-engine`, `incident-service`, `nginx-gateway`, `redis`, `prometheus`, `loki`, `grafana`) runs under an unprivileged non-root UID/GID.
- **Network Isolation:** Internal microservices (`8001–8004`), PostgreSQL (`5432`), and Redis (`6379`) are NOT bound to public host ports in `docker-compose.yml`. All external API traffic enters exclusively through the Nginx API Gateway (`:8080`).
- **Kubernetes NetworkPolicies:** Restrict pod-to-pod ingress so only the Gateway, Prometheus, and authorized peer services can reach internal service ports.

## 3. API Gateway & Transport Controls
- **Rate Limiting:** Nginx enforces `limit_req_zone` (`60r/s` with bounded burst) returning HTTP `429` on abuse.
- **Request Limits & Timeouts:** `client_max_body_size 1m`, `proxy_connect_timeout 5s`, `proxy_send_timeout 15s`, and `proxy_read_timeout 30s`.
- **Security Headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`, plus `X-Correlation-ID` propagation.
- **Input Validation:** All backend microservices validate payloads using strict Pydantic v2 schemas and return standardized error envelopes without leaking stack traces.

## 4. Database Access Controls
- PostgreSQL enforces schema-per-service ownership (`payments`, `telemetry`, `ai_engine`, `incidents`) via dedicated least-privilege database roles (`paypulse_payment`, `paypulse_telemetry`, `paypulse_ai`, `paypulse_incident`).
- `REVOKE ALL ON SCHEMA ... FROM PUBLIC` prevents cross-service table reads or writes.

## 5. Secrets Management & CI/CD Security
- Secrets are injected strictly via environment variables (`.env.example` template only; `.env`, `*.pem`, `*.key`, `credentials.json` are gitignored).
- GitHub Actions CI/CD workflows run:
  - Python dependency vulnerability scanning (`pip-audit`)
  - Node.js dependency scanning (`npm audit`)
  - Container image scanning (`aquasecurity/trivy-action`)
  - Immutable Git commit SHA image tagging to GHCR (`ghcr.io`), never echoing secrets to workflow logs.

## 6. AI Safety & Human-in-the-Loop Governance
- Configurable LLM outputs are strictly JSON-schema-validated (`AIRCAOutput`). Invalid or unavailable LLM responses fall back automatically to local statistical + deterministic RCA.
- **No Autonomous Destructive Execution:** The LLM cannot execute infrastructure commands. Simulated remediation (`POST /api/v1/incidents/{id}/remediate`) requires explicit human approval (`POST /api/v1/incidents/{id}/approve`), returning HTTP `409 Conflict` if unapproved, with full actor & timestamp audit trails recorded in the incident timeline.
