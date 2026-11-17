"""StockSense events package: producer/consumer wrappers with idempotency, DLQ and tracing."""

from stocksense_events.consumer import EventConsumer, Handler
from stocksense_events.dlq import DlqPublisher
from stocksense_events.idempotency import IdempotencyGuard
from stocksense_events.producer import EventProducer
from stocksense_events.tracing import extract_trace_context, inject_current_trace

__version__ = "0.1.0"

__all__ = [
    "DlqPublisher",
    "EventConsumer",
    "EventProducer",
    "Handler",
    "IdempotencyGuard",
    "extract_trace_context",
    "inject_current_trace",
]
