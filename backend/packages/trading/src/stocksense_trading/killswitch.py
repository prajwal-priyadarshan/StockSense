"""The kill switch (PHASE-07 §6.6). Activation needs a fresh re-authentication, is audited with a
reason, and blocks new submissions. A daily loss beyond its limit activates it automatically, and
only a re-authenticated, explicit deactivation clears it."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime


@dataclass(frozen=True)
class KillSwitch:
    active: bool = False
    reason: str = ""
    changed_at: datetime | None = None
    changed_by: str = ""

    def activate(self, *, reason: str, by: str, at: datetime, reauthenticated: bool) -> KillSwitch:
        if not reauthenticated:
            raise PermissionError("activating the kill switch needs a fresh re-authentication")
        return KillSwitch(True, reason, at, by)

    def deactivate(self, *, by: str, at: datetime, reauthenticated: bool) -> KillSwitch:
        if not reauthenticated:
            raise PermissionError("clearing the kill switch needs a fresh re-authentication")
        return KillSwitch(False, "", at, by)

    def auto_activate_on_loss(self, *, daily_pnl: float, limit: float, at: datetime) -> KillSwitch:
        """The loss monitor's trigger. It does not need a person, so it does not re-authenticate."""
        if self.active or daily_pnl > -limit:
            return self
        return replace(
            self,
            active=True,
            reason=f"daily loss {daily_pnl:,.0f} breached the {limit:,.0f} limit",
            changed_at=at,
            changed_by="system",
        )

    def blocks_submission(self) -> bool:
        return self.active
