"""W3C trace-context propagation through the event envelope's `trace` field (TRD §6.1)."""

from __future__ import annotations

from opentelemetry.context import Context
from opentelemetry.propagate import extract, inject


def inject_current_trace() -> dict[str, str]:
    """The current span's W3C traceparent/tracestate, ready to store in an envelope's `trace`."""
    carrier: dict[str, str] = {}
    inject(carrier)
    return carrier


def extract_trace_context(trace: dict[str, str]) -> Context:
    """Rebuild a span context from an envelope's `trace` field, to parent the consumer's span."""
    return extract(trace)
