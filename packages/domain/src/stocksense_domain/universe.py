"""Universe tier and versioned symbol-list types (ADR-0009: T2/Nifty 50 chosen for v1)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from stocksense_domain.types import Symbol


class UniverseTier(StrEnum):
    T1_WATCHLIST = "T1"
    T2_NIFTY50 = "T2"
    T3_NIFTY500 = "T3"


@dataclass(frozen=True, slots=True)
class Universe:
    """A named, versioned list of symbols (PHASE-02 §6.2.3: `watchlist`/`nifty50`/`nifty500`)."""

    name: str
    tier: UniverseTier
    symbols: tuple[Symbol, ...]
    version: int

    def __post_init__(self) -> None:
        if not self.symbols:
            raise ValueError("Universe must contain at least one symbol")
        if len(set(self.symbols)) != len(self.symbols):
            raise ValueError("Universe symbols must be unique")
        if self.version < 1:
            raise ValueError("Universe version must be >= 1")
