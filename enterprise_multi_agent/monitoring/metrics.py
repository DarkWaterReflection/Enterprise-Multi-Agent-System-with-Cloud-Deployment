"""Prometheus metrics.

Exposed at ``GET /metrics`` in the standard text exposition format so any
Prometheus-compatible scraper (Cloud Monitoring via the OTLP sidecar, Azure
Monitor managed Prometheus, or a self-hosted Prometheus) can ingest them.
"""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

# --- HTTP layer --------------------------------------------------------------
REQUESTS = Counter(
    "ema_http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)
REQUEST_LATENCY = Histogram(
    "ema_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "path"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60),
)

# --- Agent / workflow layer --------------------------------------------------
AGENT_LATENCY = Histogram(
    "ema_agent_duration_seconds",
    "Per-agent execution latency",
    ["agent"],
    buckets=(0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60),
)
AGENT_ERRORS = Counter(
    "ema_agent_errors_total",
    "Per-agent errors",
    ["agent", "error_type"],
)
WORKFLOW_LATENCY = Histogram(
    "ema_workflow_duration_seconds",
    "End-to-end workflow latency",
    buckets=(0.5, 1, 2.5, 5, 10, 30, 60, 120),
)
WORKFLOW_RUNS = Counter(
    "ema_workflow_runs_total",
    "Workflow runs by outcome",
    ["status"],
)

# --- LLM layer ---------------------------------------------------------------
LLM_TOKENS = Counter(
    "ema_llm_tokens_total",
    "LLM tokens consumed",
    ["provider", "model", "kind"],  # kind = prompt | completion
)
LLM_CALLS = Counter(
    "ema_llm_calls_total",
    "LLM calls by provider/model/outcome",
    ["provider", "model", "status"],
)


def metrics_response() -> tuple[bytes, str]:
    """Return (body, content_type) for the /metrics endpoint."""
    return generate_latest(), CONTENT_TYPE_LATEST
