"""Prometheus metrics definitions for the Payment Service."""

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests handled by payment-service",
    ["service", "method", "path", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["service", "method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

PAYMENT_TRANSACTIONS_TOTAL = Counter(
    "payment_transactions_total",
    "Total synthetic payment transactions generated",
    ["status", "scenario", "payment_method"],
)

PAYMENT_TRANSACTION_LATENCY_MS = Histogram(
    "payment_transaction_latency_ms",
    "Synthetic payment transaction processing latency in milliseconds",
    ["scenario"],
    buckets=(10, 25, 50, 100, 250, 500, 1000, 2000, 5000),
)

SIMULATOR_ACTIVE_SCENARIO = Gauge(
    "payment_simulator_active_scenario",
    "Indicator gauge for currently active payment scenario (1=active)",
    ["scenario"],
)
