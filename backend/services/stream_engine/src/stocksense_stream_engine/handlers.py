"""Stream-engine tick handler: bar building -> features -> writers/live state (PHASE-02 §6.5).

All six streaming features are wired end-to-end: `log_return`/`realized_vol_5m`/`realized_vol_30m`/
`vwap_deviation`/`range_expansion` from in-process rolling state, and `volume_z_score`/
`gap_vs_prev_close` from history loaded via `BarsRepository` the first time a symbol is seen
(`_state_for`, below) — a `VolumeProfile` built from backfilled minute bars, and the prior trading
day's close for the session-open gap. Both come back `None` until Price Scout has actually
backfilled that history for the symbol.

Known gap: `live:{symbol}` (via `LiveStateStore.update_quote`) only carries `ltp`/`volume`/
`prev_close`/`recv_ts` (enough for the push gateway to compute `chg` and tick-to-push latency),
not the full per-minute indicators set — PHASE-02 §6.5.5 calls for "quote + latest indicators" in
the live hash. Wiring that requires deciding how a once-a-minute value should be represented in an
every-tick hash (carry-forward vs. a separate low-frequency channel); deferred rather than done ad
hoc here.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta

from stocksense_clock import IST, Clock, minute_of_session, previous_trading_day
from stocksense_data_access import BarsRepository, LiveStateStore
from stocksense_domain import Symbol
from stocksense_events import EventProducer
from stocksense_observability import counter
from stocksense_schemas import Bar1mPayload, Bar1sPayload, SignalPayload, TickPayload
from stocksense_schemas.envelope import EventEnvelope

from stocksense_stream_engine.bar_builder import BarBuilder
from stocksense_stream_engine.features.range import RollingAverage, gap_vs_previous_close
from stocksense_stream_engine.features.range import range_expansion as compute_range_expansion
from stocksense_stream_engine.features.realized_vol import RealizedVolatility
from stocksense_stream_engine.features.returns import log_return
from stocksense_stream_engine.features.volume_profile import VolumeProfile
from stocksense_stream_engine.features.vwap import vwap_deviation as compute_vwap_deviation
from stocksense_stream_engine.signals import (
    PriceStructure,
    check_range_expansion,
    check_volume_z_score,
)
from stocksense_stream_engine.writers import BarWriter, FeaturesWriter

_REALIZED_VOL_WINDOW_30M = 20
_REALIZED_VOL_WINDOW_5M = 5
_RANGE_WINDOW = 20
_VOLUME_PROFILE_LOOKBACK_DAYS = 20

# Signal thresholds (PHASE-02 §6.5.4): not yet calibrated against live data, so these are
# starting defaults (3 standard deviations; range double its 20-bar average) rather than a
# tuned value — documented here as a gap the same way the module docstring tracks others.
_VOLUME_Z_SCORE_THRESHOLD = 3.0
_RANGE_EXPANSION_THRESHOLD = 2.0

ticks_processed_total = counter(
    "ticks_processed_total", "ticks processed by the stream engine", ["symbol"]
)
bars_emitted_total = counter("bars_emitted_total", "finalized bars emitted", ["interval"])


class SymbolState:
    def __init__(self, symbol: Symbol) -> None:
        self.symbol = symbol
        self.bar_1s = BarBuilder(symbol, timedelta(seconds=1))
        self.bar_1m = BarBuilder(symbol, timedelta(minutes=1))
        self.realized_vol_30m = RealizedVolatility(_REALIZED_VOL_WINDOW_30M)
        self.realized_vol_5m = RealizedVolatility(_REALIZED_VOL_WINDOW_5M)
        self.range_avg = RollingAverage(_RANGE_WINDOW)
        self.structure = PriceStructure()
        self.previous_close: float | None = None
        self.previous_session_close: float | None = None
        self.volume_profile: VolumeProfile | None = None
        self.last_cumulative_volume: int | None = None

    def traded_since_last_tick(self, cumulative_volume: int) -> int:
        """Shares traded since the previous tick. Broker ticks carry the session's cumulative
        volume, so a bar needs the difference. A drop means a new session has started, and the
        volume so far is the difference. The first tick after startup has no baseline and counts
        as zero, so a restart can undercount one tick but never double-count."""
        previous = self.last_cumulative_volume
        self.last_cumulative_volume = cumulative_volume
        if previous is None:
            return 0
        if cumulative_volume >= previous:
            return cumulative_volume - previous
        return cumulative_volume


class StreamEngineHandler:
    def __init__(
        self,
        clock: Clock,
        producer: EventProducer,
        bar_writer: BarWriter,
        features_writer: FeaturesWriter,
        live_state: LiveStateStore,
        bars_repo: BarsRepository,
        holidays: frozenset[date] | None = None,
    ) -> None:
        self._clock = clock
        self._producer = producer
        self._bar_writer = bar_writer
        self._features_writer = features_writer
        self._live_state = live_state
        self._bars_repo = bars_repo
        self._holidays = holidays if holidays is not None else frozenset()
        self._symbols: dict[str, SymbolState] = {}

    async def _state_for(self, symbol: Symbol, at: datetime) -> SymbolState:
        state = self._symbols.get(symbol.value)
        if state is None:
            state = SymbolState(symbol)
            state.previous_session_close = await self._load_previous_session_close(symbol, at)
            state.volume_profile = await self._build_volume_profile(symbol, at)
            self._symbols[symbol.value] = state
        return state

    async def _load_previous_session_close(self, symbol: Symbol, at: datetime) -> float | None:
        prev_day = previous_trading_day(at.astimezone(IST).date(), self._holidays)
        start = datetime.combine(prev_day, time.min, tzinfo=IST).astimezone(UTC)
        end = start + timedelta(days=1)
        bars = await self._bars_repo.read_bars("1d", symbol, start, end)
        return bars[-1].close if bars else None

    async def _build_volume_profile(self, symbol: Symbol, at: datetime) -> VolumeProfile | None:
        start = at - timedelta(days=_VOLUME_PROFILE_LOOKBACK_DAYS)
        bars = await self._bars_repo.read_bars("1m", symbol, start, at)
        if not bars:
            return None
        volumes_by_minute: dict[int, list[float]] = defaultdict(list)
        for bar in bars:
            volumes_by_minute[minute_of_session(bar.bar_start)].append(float(bar.volume))
        return VolumeProfile.from_history(volumes_by_minute)

    async def handle_tick(self, envelope: EventEnvelope[TickPayload]) -> None:
        if envelope.symbol is None:
            return  # a tick with no resolved symbol can't be attributed to any bar builder
        symbol = Symbol(envelope.symbol)
        state = await self._state_for(symbol, envelope.known_time)
        tick = envelope.payload

        qty = state.traded_since_last_tick(tick.volume)
        state.bar_1s.on_tick(envelope.known_time, tick.ltp, qty)
        state.bar_1m.on_tick(envelope.known_time, tick.ltp, qty)
        ticks_processed_total.labels(symbol=symbol.value).inc()

        now = self._clock.now()
        for bar in state.bar_1s.close_due(now):
            await self._bar_writer.write("1s", bar)
            bars_emitted_total.labels(interval="1s").inc()
            await self._producer.publish(
                "market.bars.1s",
                Bar1sPayload(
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

        for bar in state.bar_1m.close_due(now):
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

            current_range = bar.high - bar.low
            average_range = state.range_avg.update(current_range)
            range_expansion = (
                compute_range_expansion(current_range, average_range)
                if average_range is not None and average_range > 0
                else None
            )
            vwap_deviation = (
                compute_vwap_deviation(bar.close, bar.vwap)
                if bar.vwap is not None and bar.vwap > 0
                else None
            )
            gap_vs_prev_close = None
            if minute_of_session(bar.bar_start) == 0 and state.previous_session_close is not None:
                gap_vs_prev_close = gap_vs_previous_close(bar.open, state.previous_session_close)
            volume_z_score = (
                state.volume_profile.z_score(minute_of_session(bar.bar_start), float(bar.volume))
                if state.volume_profile is not None
                else None
            )

            for crossing in (
                check_range_expansion(range_expansion, _RANGE_EXPANSION_THRESHOLD, "1m")
                if range_expansion is not None
                else None,
                check_volume_z_score(volume_z_score, _VOLUME_Z_SCORE_THRESHOLD, "1m"),
                *state.structure.update(bar.high, bar.low, bar.close, vwap_deviation),
            ):
                if crossing is None:
                    continue
                await self._producer.publish(
                    "market.signals",
                    SignalPayload(
                        signal_type=crossing.signal_type,
                        value=crossing.value,
                        threshold=crossing.threshold,
                        window=crossing.window,
                        z_score=crossing.z_score,
                    ),
                    symbol=symbol.value,
                )

            ret = None
            realized_vol_30m = None
            realized_vol_5m = None
            if state.previous_close is not None:
                ret = log_return(bar.close, state.previous_close)
                realized_vol_30m = state.realized_vol_30m.update(ret)
                realized_vol_5m = state.realized_vol_5m.update(ret)

            # Written for every finalized bar, not only once `log_return` has a previous close to
            # compare against: `gap_vs_prev_close` in particular is a session-open feature that
            # fires exactly on a symbol's first bar of the day, which is also the bar where
            # `previous_close` (the prior *minute's* close) is still unset.
            await self._features_writer.write_1m(
                {
                    "symbol": symbol.value,
                    "bar_start": bar.bar_start,
                    "log_return": ret,
                    "realized_vol_5m": realized_vol_5m,
                    "realized_vol_30m": realized_vol_30m,
                    "vwap_deviation": vwap_deviation,
                    "volume_z_score": volume_z_score,
                    "range_expansion": range_expansion,
                    "gap_vs_prev_close": gap_vs_prev_close,
                }
            )
            state.previous_close = bar.close

        latest = state.bar_1m.latest_open_bar()
        if latest is not None:
            fields = {
                "ltp": str(tick.ltp),
                "volume": str(tick.volume),
                # Carried so the push relay can observe tick-to-push latency at flush time
                # (PHASE-02 §6.11.1) without a separate channel just for timestamps.
                "recv_ts": tick.recv_ts.isoformat(),
            }
            if state.previous_session_close is not None:
                # Carried so the push gateway can compute `chg` without its own DB access
                # (PHASE-02 §6.7.3 quote message); the full live indicators set is still a
                # documented gap, see the stream-engine module docstring.
                fields["prev_close"] = str(state.previous_session_close)
            await self._live_state.update_quote(symbol.value, fields)
