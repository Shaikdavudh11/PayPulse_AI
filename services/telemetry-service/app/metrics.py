"""Prometheus metrics definitions for Telemetry Service."""

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests handled by telemetry-service",
    ["service", "method", "path", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["service", "method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

TELEMETRY_EVENTS_INGESTED_TOTAL = Counter(
    "telemetry_events_ingested_total",
    "Total normalized telemetry events ingested",
    ["service_name", "category", "severity"],
)

TELEMETRY_METRICS_INGESTED_TOTAL = Counter(
    "telemetry_metrics_ingested_total",
    "Total telemetry metric snapshots ingested",
    ["service_name"],
)

TELEMETRY_SERVICE_AVAILABILITY = Gauge(
    "telemetry_service_availability",
    "Latest tracked availability (0.0-1.0) per service",
    ["service_name"],
)
