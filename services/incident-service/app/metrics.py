"""Prometheus metrics definitions for Incident Management Service."""

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests handled by incident-service",
    ["service", "method", "path", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["service", "method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

INCIDENTS_TOTAL = Counter(
    "incidents_created_total",
    "Total incidents created by severity",
    ["severity"],
)

INCIDENT_REMEDIATIONS_TOTAL = Counter(
    "incident_remediations_total",
    "Total simulated remediations executed",
    ["outcome"],
)

INCIDENT_PROCESSING_DURATION_SECONDS = Histogram(
    "incident_processing_duration_seconds",
    "Incident processing and remediation verification duration in seconds",
    ["operation"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

ACTIVE_INCIDENTS_GAUGE = Gauge(
    "active_incidents_count",
    "Current number of unresolved incidents",
)
