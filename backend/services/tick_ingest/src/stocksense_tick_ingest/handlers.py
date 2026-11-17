"""Tick ingestor pipeline: normalise -> archive -> publish `market.ticks`, tracking gaps
(PHASE-02 §6.4).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from stocksense_clock import Clock
from stocksense_domain import MarketSessionState
from stocksense_events import EventProducer
from stocksense_observability import counter, get_logger
from stocksense_schemas import GapDetectedPayload

from stocksense_tick_ingest.archive import TickArchive
from stocksense_tick_ingest.gap_detector import GapDetector
from stocksense_tick_ingest.normaliser import normalise_tick

logger = get_logger(__name__)

ticks_ingested_total = counter("ticks_ingested_total", "raw ticks ingested from the broker feed")

_GAP_CHECK_SESSIONS = frozenset({MarketSessionState.NORMAL, MarketSessionState.CLOSING})


class TickIngestHandler:
    def __init__(
        self,
        clock: Clock,
        producer: EventProducer,
        gap_detector: GapDetector,
        archive: TickArchive | None,
        instrument_to_symbol: dict[int, str],
    ) -> None:
        self._clock = clock
        self._producer = producer
        self._gap_detector = gap_detector
        self._archive = archive
        self._instrument_to_symbol = instrument_to_symbol
        self.last_tick_at: datetime | None = None

    async def handle_batch(self, raw_ticks: list[dict[str, Any]]) -> None:
        for raw in raw_ticks:
            await self._handle_one(raw)

    async def _handle_one(self, raw: dict[str, Any]) -> None:
        received_at = self._clock.now()
        self.last_tick_at = received_at
        payload = normalise_tick(raw, received_at)
        ticks_ingested_total.inc()

        self._gap_detector.record_tick(payload.instrument_token, received_at)
        if self._archive is not None:
            self._archive.add(raw)
            if self._archive.should_flush:
                await self._archive.flush()

        symbol = self._instrument_to_symbol.get(payload.instrument_token)
        await self._producer.publish("market.ticks", payload, symbol=symbol)

    async def check_gaps(self) -> None:
        """Call periodically for every actively-subscribed instrument (driven by `Clock`)."""
        now = self._clock.now()
        # Silence outside the trading session is expected, not a gap (PHASE-02 §6.4.4).
        if self._clock.market_session(now) not in _GAP_CHECK_SESSIONS:
            return
        for instrument_token in list(self._instrument_to_symbol):
            gap = self._gap_detector.check(instrument_token, now)
            if gap is None:
                continue
            logger.warning(
                "market_gap_detected",
                extra={"instrument_token": instrument_token, "gap_seconds": gap.gap_seconds},
            )
            await self._producer.publish(
                "market.gap.detected",
                GapDetectedPayload(
                    instrument_token=gap.instrument_token,
                    last_tick_at=gap.last_tick_at,
                    detected_at=gap.detected_at,
                    gap_seconds=gap.gap_seconds,
                ),
                symbol=self._instrument_to_symbol.get(instrument_token),
            )
