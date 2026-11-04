from prometheus_client import CollectorRegistry
from stocksense_observability.metrics import counter, gauge, histogram, render_latest


def test_counter_is_registered_with_prefix_and_incrementable() -> None:
    registry = CollectorRegistry()
    import stocksense_observability.metrics as metrics_module

    original_registry = metrics_module.REGISTRY
    metrics_module.REGISTRY = registry
    try:
        c = counter("things_total", "count of things")
        c.inc()
        c.inc()
        body, content_type = render_latest()
        assert b"stocksense_things_total 2.0" in body
        assert "text/plain" in content_type
    finally:
        metrics_module.REGISTRY = original_registry


def test_histogram_observes_values() -> None:
    registry = CollectorRegistry()
    import stocksense_observability.metrics as metrics_module

    original_registry = metrics_module.REGISTRY
    metrics_module.REGISTRY = registry
    try:
        h = histogram("latency_seconds", "latency", buckets=(0.1, 1, 5))
        h.observe(0.5)
        body, _ = render_latest()
        assert b"stocksense_latency_seconds_count 1.0" in body
    finally:
        metrics_module.REGISTRY = original_registry


def test_gauge_can_be_set_and_overwritten() -> None:
    registry = CollectorRegistry()
    import stocksense_observability.metrics as metrics_module

    original_registry = metrics_module.REGISTRY
    metrics_module.REGISTRY = registry
    try:
        g = gauge("coverage_ratio", "coverage", ["model"])
        g.labels(model="belief_v1").set(0.81)
        g.labels(model="belief_v1").set(0.79)  # a gauge overwrites, unlike a counter
        body, _ = render_latest()
        assert b'stocksense_coverage_ratio{model="belief_v1"} 0.79' in body
    finally:
        metrics_module.REGISTRY = original_registry
