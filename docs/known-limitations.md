# PayPulse AI — Known Limitations & Scope Boundaries

1. **Synthetic Payment Environment Only:**
   All transactions, merchant categories, error codes, and upstream dependencies (`synthetic-ledger-db`, `synthetic-clearing-switch`, `synthetic-fraud-scorer`) are deterministic simulations. PayPulse AI intentionally never connects to live UPI, NPCI, or banking payment rails.

2. **LLM Provider Configuration & Local Fallback:**
   When `LLM_PROVIDER=none` or `LLM_API_KEY` is omitted, the AI Engine operates in `statistical_deterministic_fallback` mode using Scikit-learn `IsolationForest`, directional Z-scores, correlation rules, and structured SRE runbooks. Setting `LLM_PROVIDER=gemini` or `openai_compatible` enables LLM-augmented JSON RCA.

3. **Gateway Authentication Enforcement:**
   Nginx forwards `Authorization`, `X-API-Key`, and `X-Correlation-ID` headers, and backend services enforce internal service token headers and human SRE approval trails. Full OIDC/JWT validation at the gateway edge (`oauth2-proxy` or Nginx `auth_request`) should be wired to an enterprise IdP before internet-facing production exposure.

4. **Single-Node Local Observability Storage:**
   The Docker Compose stack runs single-instance Prometheus, Loki (filesystem TSDB), and Grafana for local reproducibility. Production Kubernetes deployments should use HA object storage for Loki and Thanos/Mimir or managed Prometheus.

5. **Offline / Restricted Proxy Environments:**
   In environments with corporate TLS inspection proxies on Docker Hub or Terraform Registry, `terraform init` requires network access to `registry.terraform.io` to download the AWS provider (`terraform fmt -check` and `kubectl kustomize` run fully offline).
