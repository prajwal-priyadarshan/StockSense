"""UUIDv7 generation (RFC 9562), portable across Python 3.11+.

The standard library gains ``uuid.uuid7()`` only in newer CPython releases; this project targets
3.11+ (ADR-0002), so a small in-house generator is used instead. Uses the "monotonic counter"
method from RFC 9562 §6.2: IDs generated within the same millisecond are strictly increasing.
"""

from __future__ import annotations

import os
import threading
import time
import uuid

_lock = threading.Lock()
_last_ts_ms = 0
_counter = 0
_MAX_COUNTER = 0x0FFF  # 12 bits


def uuid7() -> uuid.UUID:
    """Generate a time-ordered UUIDv7, monotonic within (and across) a millisecond."""
    global _last_ts_ms, _counter

    with _lock:
        ts_ms = int(time.time() * 1000)
        if ts_ms <= _last_ts_ms:
            ts_ms = _last_ts_ms
            _counter += 1
            if _counter > _MAX_COUNTER:
                # Exhausted this millisecond's counter space; borrow the next millisecond
                # so ordering stays strictly increasing rather than wrapping.
                ts_ms += 1
                _counter = 0
                _last_ts_ms = ts_ms
        else:
            _last_ts_ms = ts_ms
            _counter = 0
        rand_a = _counter & _MAX_COUNTER
        rand_b = int.from_bytes(os.urandom(8), "big") & 0x3FFFFFFFFFFFFFFF  # 62 bits

    value = (ts_ms & 0xFFFFFFFFFFFF) << 80
    value |= 0x7 << 76
    value |= rand_a << 64
    value |= 0b10 << 62
    value |= rand_b
    return uuid.UUID(int=value)


def is_uuid7(value: uuid.UUID) -> bool:
    """True if `value` has the UUIDv7 version nibble set."""
    return value.version == 7
