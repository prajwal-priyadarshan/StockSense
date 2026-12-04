"""The registry of analyst agents. A new agent is added here and is then checked by the contract
test, run daily and shown in deep analysis."""

from __future__ import annotations

from typing import Final

from stocksense_agents.analysts.news import NewsAnalyst
from stocksense_agents.analysts.quant import QuantAnalyst
from stocksense_agents.analysts.regime import RegimeAnalyst
from stocksense_agents.analysts.technical import TechnicalAnalyst
from stocksense_agents.base import Analyst

ANALYSTS: Final[tuple[Analyst, ...]] = (
    TechnicalAnalyst(),
    QuantAnalyst(),
    RegimeAnalyst(),
    NewsAnalyst(),
)

__all__ = ["ANALYSTS", "NewsAnalyst", "QuantAnalyst", "RegimeAnalyst", "TechnicalAnalyst"]
