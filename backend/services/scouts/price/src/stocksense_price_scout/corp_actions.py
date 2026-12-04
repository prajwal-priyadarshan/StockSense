"""Corporate actions storage and adjustment factors (PHASE-02 §6.3.3).

Kite Connect's core REST API has no dedicated, documented corporate-actions endpoint this could
confidently target (unlike the historical-data and instruments endpoints used elsewhere in this
service). Candidate sources are noted in `docs/research/nse-libraries.md` (`nselib`) but weren't
wired here — this module implements the storage shape and adjustment-factor math only; the actual
data source is a follow-up, in the spirit of Phase 00's `[VERIFY]` convention for unresolved
external facts.

Not used with Angel One: its history is already adjusted for splits and bonuses (see
`refresh.py`), so applying these factors on top would adjust twice.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from stocksense_data_access import BitemporalRepository, PostgresPool


@dataclass(frozen=True)
class CorpAction:
    symbol: str
    action_type: str  # "split" | "bonus" | "dividend"
    ex_date: date
    ratio_from: float | None = None
    ratio_to: float | None = None
    dividend_amount: float | None = None


def adjustment_factor(action: CorpAction) -> float:
    """The multiplicative factor applied to pre-ex-date raw prices to make them comparable to
    post-ex-date prices. Splits/bonuses only — dividends don't adjust the price series here;
    raw bars are always kept unadjusted (PHASE-02 §6.3.3), this factor is for a later adjustment
    view.
    """
    if action.action_type in ("split", "bonus"):
        if action.ratio_from is None or action.ratio_to is None:
            raise ValueError("split/bonus actions require ratio_from and ratio_to")
        if action.ratio_from <= 0 or action.ratio_to <= 0:
            raise ValueError("ratio_from/ratio_to must be positive")
        return action.ratio_from / action.ratio_to
    return 1.0


class CorpActionsRepository(BitemporalRepository):
    def __init__(self, pool: PostgresPool) -> None:
        super().__init__(pool, table="market.corp_actions")

    async def record(self, action: CorpAction, known_time: datetime) -> None:
        await self.insert_fact(
            {
                "symbol": action.symbol,
                "action_type": action.action_type,
                "ex_date": action.ex_date,
                "ratio_from": action.ratio_from,
                "ratio_to": action.ratio_to,
                "dividend_amount": action.dividend_amount,
                "known_time": known_time,
            }
        )
