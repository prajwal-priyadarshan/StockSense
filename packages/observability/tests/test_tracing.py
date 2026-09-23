from opentelemetry import trace as trace_api
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from stocksense_observability.tracing import configure_tracing, current_trace_id


def test_current_trace_id_is_none_without_active_span() -> None:
    assert current_trace_id() is None


def test_get_tracer_and_current_trace_id_round_trip() -> None:
    # A local, synchronous, in-memory provider - no network I/O, unlike configure_tracing's OTLP
    # exporter - so this only exercises get_tracer()/current_trace_id()'s own logic.
    provider = TracerProvider()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test")

    with tracer.start_as_current_span("unit-test-span"):
        trace_id = current_trace_id()
        assert trace_id is not None
        assert len(trace_id) == 32
    assert current_trace_id() is None
    assert len(exporter.get_finished_spans()) == 1


def test_configure_tracing_installs_a_global_provider() -> None:
    # Shut the provider down immediately, before any span is recorded, so nothing is ever queued
    # for export - this avoids a background flush retrying against a non-existent collector.
    provider = configure_tracing("test-service", "http://localhost:4318/v1/traces")
    try:
        assert trace_api.get_tracer_provider() is provider
    finally:
        provider.shutdown()
