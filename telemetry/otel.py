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
        endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
        if endpoint:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

            insecure = os.environ.get("OTEL_EXPORTER_OTLP_INSECURE", "false").lower() == "true"
            exporter = OTLPSpanExporter(endpoint=endpoint, insecure=insecure)
            provider.add_span_processor(BatchSpanProcessor(exporter))
        elif os.environ.get("OTEL_CONSOLE_EXPORT", "").lower() == "true":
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


def instrument_fastapi_app(application, service_name: str) -> None:
    """Add HTTP server spans and W3C parent-context extraction to a FastAPI app."""
    configure_otel(service_name)

    @application.middleware("http")
    async def _trace_http_request(request, call_next):
        parent = extract_trace_context(dict(request.headers))
        tracer = get_tracer(service_name)
        with tracer.start_as_current_span(
            f"{request.method} {request.url.path}", context=parent
        ) as span:
            span.set_attribute("http.request.method", request.method)
            span.set_attribute("http.route", request.url.path)
            try:
                response = await call_next(request)
                span.set_attribute("http.response.status_code", response.status_code)
                if response.status_code >= 500:
                    span.set_attribute("error", True)
                return response
            except Exception as exc:
                span.record_exception(exc)
                span.set_attribute("error", True)
                raise
