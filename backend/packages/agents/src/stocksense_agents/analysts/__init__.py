"""The registry of analyst agents. A new agent is added here and is then checked by the contract
test, run daily and shown in deep analysis."""

from __future__ import annotations

from typing import Final

from stocksense_agents.analysts.flow import FlowAnalyst
from stocksense_agents.analysts.fundamental import FundamentalAnalyst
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
    FundamentalAnalyst(),
    FlowAnalyst(),
)

__all__ = [
    "ANALYSTS",
    "FlowAnalyst",
    "FundamentalAnalyst",
    "NewsAnalyst",
    "QuantAnalyst",
    "RegimeAnalyst",
    "TechnicalAnalyst",
]
