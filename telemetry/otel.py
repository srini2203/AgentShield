"""OpenTelemetry tracer configuration and W3C traceparent propagation helpers."""

from __future__ import annotations

import os
from typing import Mapping

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

_CONFIGURED = False
_PROPAGATOR = TraceContextTextMapPropagator()


def configure_otel(service_name: str = "agentshield-platform") -> trace.Tracer:
    """Initialize OpenTelemetry TracerProvider once per process."""
    global _CONFIGURED
    if not _CONFIGURED:
        provider = TracerProvider(
            resource=Resource.create({"service.name": service_name})
        )
        if os.environ.get("OTEL_CONSOLE_EXPORT", "").lower() == "true":
            provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)
        _CONFIGURED = True
    return trace.get_tracer(service_name)


def get_tracer(name: str = "agentshield.platform") -> trace.Tracer:
    """Return an OpenTelemetry tracer (never records prompts or credentials)."""
    configure_otel()
    return trace.get_tracer(name)


def inject_trace_headers(headers: dict[str, str]) -> dict[str, str]:
    """Inject W3C traceparent/tracestate into outbound HTTP headers."""
    _PROPAGATOR.inject(headers)
    return headers


def extract_trace_context(headers: Mapping[str, str]):
    """Extract W3C trace context from inbound HTTP headers."""
    return _PROPAGATOR.extract(carrier=dict(headers))


def current_trace_id_hex() -> str | None:
    """Return the active 32-char hex trace ID if a valid span is active."""
    span = trace.get_current_span()
    ctx = span.get_span_context() if span else None
    if ctx and ctx.is_valid:
        return format(ctx.trace_id, "032x")
    return None
