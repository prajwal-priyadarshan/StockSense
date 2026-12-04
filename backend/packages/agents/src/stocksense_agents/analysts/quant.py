"""The Quant Analyst: volatility and the likely price range. No language model.

It states how wide the plausible range is; it takes no view on direction, so its stance is always
neutral.
"""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import Final

from stocksense_quant.features import log_returns
from stocksense_quant.volatility import ewma_sigma_horizon

from stocksense_agents.analysts.price import price_evidence, usable_series
from stocksense_agents.base import AgentReport, AnalysisContext, no_data

HORIZONS: Final = (1, 5, 20)
_Z80: Final = NormalDist().inv_cdf(0.9)  # the 80 percent range leaves a tenth in each tail


class QuantAnalyst:
    name = "quant"
    source = "quant"
    title = "Quant Analyst"
    looks_at = "Volatility and the likely price range"
    scored = True

    def analyse(self, context: AnalysisContext) -> AgentReport:
        series = usable_series(context)
        if isinstance(series, str):
            return no_data(self.name, context, series)
        returns = log_returns(series.closes)
        metrics: dict[str, float] = {}
        for horizon in HORIZONS:
            sigma = ewma_sigma_horizon(returns, horizon)
            metrics[f"range80_up_{horizon}"] = math.exp(_Z80 * sigma) - 1.0
            metrics[f"range80_down_{horizon}"] = math.exp(-_Z80 * sigma) - 1.0
        ranges = ", ".join(
            f"{metrics[f'range80_down_{h}']:+.1%} to {metrics[f'range80_up_{h}']:+.1%} "
            f"over {h} session{'s' if h != 1 else ''}"
            for h in HORIZONS
        )
        return AgentReport(
            self.name,
            context.symbol,
            context.as_of,
            "ok",
            "neutral",
            f"80 percent price range: {ranges}.",
            price_evidence(context.symbol, series, self.source),
            metrics,
            series.dates[-1],
        )
