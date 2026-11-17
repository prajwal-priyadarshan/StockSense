import uuid
from decimal import Decimal

import pytest
from stocksense_domain import EventId, Money, Pct, SnapshotId, Symbol
from stocksense_domain._uuid7 import uuid7


def test_symbol_normalises_and_validates() -> None:
    assert Symbol.parse(" infy ").value == "INFY"
    assert Symbol("M&M").value == "M&M"
    assert Symbol("BAJAJ-AUTO").value == "BAJAJ-AUTO"
    with pytest.raises(ValueError):
        Symbol("bad symbol!")


def test_money_quantizes_and_supports_arithmetic() -> None:
    a = Money.from_rupees("10.1")
    assert a.amount == Decimal("10.10")
    b = Money.from_rupees("5")
    assert (Money.from_rupees("10") + b).amount == Decimal("15.00")
    assert (Money.from_rupees("10") - b).amount == Decimal("5.00")


def test_pct_round_trips_percent() -> None:
    p = Pct.from_percent(5)
    assert p.fraction == Decimal("0.05")
    assert p.as_percent == Decimal("5")
    with pytest.raises(ValueError):
        Pct(Decimal("NaN"))


def test_event_id_requires_uuid7() -> None:
    eid = EventId.new()
    assert EventId.parse(str(eid.value)) == eid
    with pytest.raises(ValueError):
        EventId(uuid.uuid4())


def test_uuid7_monotonic_within_and_across_calls() -> None:
    ids = [uuid7() for _ in range(5000)]
    assert all(a.int < b.int for a, b in zip(ids, ids[1:], strict=False))
    assert all(u.version == 7 for u in ids)


def test_snapshot_id_is_deterministic() -> None:
    a = SnapshotId.from_parts("watermark-1", "offset-2", "model-v1", "config-v3")
    b = SnapshotId.from_parts("watermark-1", "offset-2", "model-v1", "config-v3")
    c = SnapshotId.from_parts("watermark-1", "offset-2", "model-v1", "config-v4")
    assert a == b
    assert a != c
    with pytest.raises(ValueError):
        SnapshotId("not-a-hash")
