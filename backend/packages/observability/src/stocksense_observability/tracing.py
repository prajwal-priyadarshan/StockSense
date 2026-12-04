"""OpenTelemetry tracer setup, exporting to the collector (PHASE-01 §6.3.2, ARCHITECTURE §11)."""

from __future__ import annotations

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Tracer


def configure_tracing(service: str, otlp_endpoint: str | None) -> TracerProvider:
    """Install a global `TracerProvider` exporting spans to `otlp_endpoint` (the collector).

    `otlp_endpoint` is the full traces path, e.g. `http://localhost:4318/v1/traces`. With None the
    provider still records trace ids for logs but exports nothing, so no collector is needed.
    """
    provider = TracerProvider(resource=Resource.create({SERVICE_NAME: service}))
    if otlp_endpoint:
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint)))
    trace.set_tracer_provider(provider)
    return provider


def get_tracer(name: str) -> Tracer:
    return trace.get_tracer(name)


def current_trace_id() -> str | None:
    """The active span's 32-hex-char trace ID, or None if there is no active span."""
    span = trace.get_current_span()
    context = span.get_span_context()
    if not context.is_valid:
        return None
    return format(context.trace_id, "032x")
