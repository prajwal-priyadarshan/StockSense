"""Time-based one-time passwords, for brokers that log in with a TOTP (Angel One)."""

from __future__ import annotations

from datetime import datetime

import pyotp


def totp_code(secret: str, at: datetime) -> str:
    """The code for `secret` at the given time. The caller passes the injected clock's time."""
    return pyotp.TOTP(secret).at(at)
