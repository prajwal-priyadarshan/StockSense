"""StockSense observability package: structured logging, tracing, metrics and health helpers."""

from stocksense_observability.health import HealthCheck, HealthStatus, run_checks
from stocksense_observability.logging import bind_context, configure_logging, get_logger
from stocksense_observability.metrics import counter, gauge, histogram, render_latest
from stocksense_observability.tracing import configure_tracing, current_trace_id, get_tracer

__version__ = "0.1.0"

__all__ = [
    "HealthCheck",
    "HealthStatus",
    "bind_context",
    "configure_logging",
    "configure_tracing",
    "counter",
    "current_trace_id",
    "gauge",
    "get_logger",
    "get_tracer",
    "histogram",
    "render_latest",
    "run_checks",
]
