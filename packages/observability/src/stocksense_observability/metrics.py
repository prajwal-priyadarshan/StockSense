"""Prometheus metrics helpers, exposed over a standard `/metrics` endpoint (PHASE-01 §6.3.3)."""

from __future__ import annotations

from collections.abc import Sequence

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

REGISTRY = CollectorRegistry(auto_describe=True)

_PREFIX = "stocksense_"


def counter(name: str, description: str, labelnames: Sequence[str] = ()) -> Counter:
    return Counter(f"{_PREFIX}{name}", description, labelnames=labelnames, registry=REGISTRY)


_DEFAULT_BUCKETS: tuple[float, ...] = tuple(Histogram.DEFAULT_BUCKETS)


def histogram(
    name: str,
    description: str,
    labelnames: Sequence[str] = (),
    buckets: Sequence[float] = _DEFAULT_BUCKETS,
) -> Histogram:
    return Histogram(
        f"{_PREFIX}{name}",
        description,
        labelnames=labelnames,
        registry=REGISTRY,
        buckets=buckets,
    )


def gauge(name: str, description: str, labelnames: Sequence[str] = ()) -> Gauge:
    """A point-in-time value that can go up or down, e.g. a calibration statistic recomputed on
    each request rather than accumulated (PHASE-03 §16 2026-10-13: the calibration dashboard)."""
    return Gauge(f"{_PREFIX}{name}", description, labelnames=labelnames, registry=REGISTRY)


def render_latest() -> tuple[bytes, str]:
    """The current metrics payload and its content-type, ready to serve on `/metrics`."""
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
