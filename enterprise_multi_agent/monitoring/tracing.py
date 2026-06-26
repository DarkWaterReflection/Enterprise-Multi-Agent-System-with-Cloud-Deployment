"""Optional OpenTelemetry tracing.

Tracing is best-effort: if the OTEL SDK isn't installed or tracing is disabled
the helpers become no-ops, so the platform never hard-depends on a collector.
When enabled, FastAPI is auto-instrumented and spans are exported via OTLP.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from typing import Any

from enterprise_multi_agent.monitoring.logging import get_logger

logger = get_logger(__name__)
_TRACER: Any = None


def configure_tracing(app: Any, service_name: str, enabled: bool) -> None:
    """Best-effort OTEL setup. Silently degrades if the SDK is missing."""
    global _TRACER
    if not enabled:
        return
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(provider)
        FastAPIInstrumentor.instrument_app(app)
        _TRACER = trace.get_tracer(service_name)
        logger.info("tracing_enabled", service=service_name)
    except Exception as exc:  # pragma: no cover - optional dependency path
        logger.warning("tracing_setup_failed", error=str(exc))


@contextlib.contextmanager
def span(name: str, **attributes: Any) -> Iterator[None]:
    """Context manager that opens an OTEL span when tracing is active."""
    if _TRACER is None:
        yield
        return
    with _TRACER.start_as_current_span(name) as s:  # pragma: no cover
        for k, v in attributes.items():
            s.set_attribute(k, v)
        yield
