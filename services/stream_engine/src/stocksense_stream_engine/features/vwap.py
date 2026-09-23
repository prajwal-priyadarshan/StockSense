"""Deviation of price from VWAP (PHASE-02 §6.5.3)."""

from __future__ import annotations


def vwap_deviation(price: float, vwap: float) -> float:
    """Fractional deviation of `price` from `vwap` (0.01 == 1% above VWAP)."""
    if vwap <= 0:
        raise ValueError("vwap must be positive")
    return (price - vwap) / vwap
