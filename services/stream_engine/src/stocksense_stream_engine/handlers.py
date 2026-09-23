"""Stream-engine tick handler: bar building -> features -> writers/live state (PHASE-02 §6.5).

Scope note: `log_return`/`realized_vol_30m` are wired end-to-end as the reference path proving the
pattern. `realized_vol_5m`, `vwap_deviation`, `volume_z_score` and `gap_vs_prev_close` have fully
implemented, tested pure functions (`features/*.py`) but aren't wired into this live handler yet —
`vwap_deviation` needs no extra state (trivial to add), `volume_z_score` needs a `VolumeProfile`
built from backfilled history (Price Scout, not yet run against a live account), and
`gap_vs_prev_close` needs the prior session's close carried across a restart. Wire each in once
its prerequisite exists, rather than shipping it against fabricated inputs now.
"""

from __future__ import annotations

from datetime import timedelta

from stocksense_clock import Clock
from stocksense_data_access import LiveStateStore
from stocksense_domain import Symbol
from stocksense_events import EventProducer
from stocksense_observability import counter
from stocksense_schemas import Bar1mPayload, TickPayload
from stocksense_schemas.envelope import EventEnvelope

from stocksense_stream_engine.bar_builder import BarBuilder
from stocksense_stream_engine.features.realized_vol import RealizedVolatility
from stocksense_stream_engine.features.returns import log_return
from stocksense_stream_engine.writers import BarWriter, FeaturesWriter

_REALIZED_VOL_WINDOW = 20

ticks_processed_total = counter(
    "ticks_processed_total", "ticks processed by the stream engine", ["symbol"]
)
bars_emitted_total = counter("bars_emitted_total", "finalized bars emitted", ["interval"])


class SymbolState:
    def __init__(self, symbol: Symbol) -> None:
        self.symbol = symbol
        self.bar_1m = BarBuilder(symbol, timedelta(minutes=1))
        self.realized_vol = RealizedVolatility(_REALIZED_VOL_WINDOW)
        self.previous_close: float | None = None


class StreamEngineHandler:
    def __init__(
        self,
        clock: Clock,
        producer: EventProducer,
        bar_writer: BarWriter,
        features_writer: FeaturesWriter,
        live_state: LiveStateStore,
    ) -> None:
        self._clock = clock
        self._producer = producer
        self._bar_writer = bar_writer
        self._features_writer = features_writer
        self._live_state = live_state
        self._symbols: dict[str, SymbolState] = {}

    def _state_for(self, symbol: Symbol) -> SymbolState:
        state = self._symbols.get(symbol.value)
        if state is None:
            state = SymbolState(symbol)
            self._symbols[symbol.value] = state
        return state

    async def handle_tick(self, envelope: EventEnvelope[TickPayload]) -> None:
        if envelope.symbol is None:
            return  # a tick with no resolved symbol can't be attributed to any bar builder
        symbol = Symbol(envelope.symbol)
        state = self._state_for(symbol)
        tick = envelope.payload

        state.bar_1m.on_tick(envelope.known_time, tick.ltp, tick.volume)
        ticks_processed_total.labels(symbol=symbol.value).inc()

        for bar in state.bar_1m.close_due(self._clock.now()):
            await self._bar_writer.write("1m", bar)
            bars_emitted_total.labels(interval="1m").inc()

            await self._producer.publish(
                "market.bars.1m",
                Bar1mPayload(
                    open=bar.open,
                    high=bar.high,
                    low=bar.low,
                    close=bar.close,
                    volume=bar.volume,
                    vwap=bar.vwap,
                    trades=bar.trades,
                    bar_start=bar.bar_start,
                    bar_end=bar.bar_end,
                    is_final=bar.is_final,
                ),
                symbol=symbol.value,
            )

            if state.previous_close is not None:
                ret = log_return(bar.close, state.previous_close)
                realized_vol = state.realized_vol.update(ret)
                await self._features_writer.write_1m(
                    {
                        "symbol": symbol.value,
                        "bar_start": bar.bar_start,
                        "log_return": ret,
                        "realized_vol_5m": None,
                        "realized_vol_30m": realized_vol,
                        "vwap_deviation": None,
                        "volume_z_score": None,
                        "range_expansion": None,
                        "gap_vs_prev_close": None,
                    }
                )
            state.previous_close = bar.close

        latest = state.bar_1m.latest_open_bar()
        if latest is not None:
            await self._live_state.update_quote(
                symbol.value, {"ltp": str(tick.ltp), "volume": str(tick.volume)}
            )
