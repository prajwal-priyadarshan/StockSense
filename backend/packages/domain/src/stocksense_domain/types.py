"""Core value types shared across StockSense services (ARCHITECTURE §14, PHASE-01 §6.9)."""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from decimal import Decimal

from stocksense_domain._uuid7 import is_uuid7, uuid7

_SYMBOL_RE = re.compile(r"^[A-Z0-9&-]{1,20}$")


@dataclass(frozen=True, slots=True, order=True)
class Symbol:
    """An NSE trading symbol, e.g. `INFY`, `M&M`, `BAJAJ-AUTO`."""

    value: str

    def __post_init__(self) -> None:
        if not _SYMBOL_RE.match(self.value):
            raise ValueError(f"invalid NSE symbol: {self.value!r}")

    def __str__(self) -> str:
        return self.value

    @classmethod
    def parse(cls, raw: str) -> Symbol:
        return cls(raw.strip().upper())


@dataclass(frozen=True, slots=True, order=True)
class Money:
    """An amount in INR, stored as a Decimal quantized to paise (2 decimal places)."""

    amount: Decimal

    def __post_init__(self) -> None:
        quantized = self.amount.quantize(Decimal("0.01"))
        object.__setattr__(self, "amount", quantized)

    @classmethod
    def from_rupees(cls, value: str | int | float | Decimal) -> Money:
        return cls(Decimal(str(value)))

    def __add__(self, other: Money) -> Money:
        return Money(self.amount + other.amount)

    def __sub__(self, other: Money) -> Money:
        return Money(self.amount - other.amount)

    def __mul__(self, factor: int | Decimal) -> Money:
        return Money(self.amount * Decimal(factor))

    def __str__(self) -> str:
        return f"₹{self.amount}"


@dataclass(frozen=True, slots=True, order=True)
class Pct:
    """A fractional quantity (0.05 == 5%), used for returns, probabilities and thresholds."""

    fraction: Decimal

    def __post_init__(self) -> None:
        if not self.fraction.is_finite():
            raise ValueError("Pct must be a finite value")

    @classmethod
    def from_percent(cls, value: str | int | float | Decimal) -> Pct:
        return cls(Decimal(str(value)) / Decimal(100))

    @property
    def as_percent(self) -> Decimal:
        return self.fraction * Decimal(100)

    def __str__(self) -> str:
        return f"{self.as_percent}%"


@dataclass(frozen=True, slots=True, order=True)
class EventId:
    """A UUIDv7 event identifier (TRD §6.1) — time-ordered, globally unique, idempotency key."""

    value: uuid.UUID

    def __post_init__(self) -> None:
        if not is_uuid7(self.value):
            raise ValueError(f"EventId must be a UUIDv7, got version {self.value.version}")

    @classmethod
    def new(cls) -> EventId:
        return cls(uuid7())

    @classmethod
    def parse(cls, raw: str) -> EventId:
        return cls(uuid.UUID(raw))

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True, slots=True, order=True)
class SnapshotId:
    """A content hash over the data state pinned by a run (ARCHITECTURE §3.5)."""

    digest: str

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9a-f]{64}", self.digest):
            raise ValueError("SnapshotId digest must be a 64-char lowercase hex sha256 digest")

    @classmethod
    def from_parts(cls, *parts: str) -> SnapshotId:
        """Deterministically hash ordered parts (e.g. market watermark, evidence offset,
        model versions, config version) into a stable snapshot identifier."""
        hasher = hashlib.sha256()
        for part in parts:
            hasher.update(part.encode("utf-8"))
            hasher.update(b"\x1f")  # unit separator, prevents part-boundary collisions
        return cls(hasher.hexdigest())

    def __str__(self) -> str:
        return self.digest
