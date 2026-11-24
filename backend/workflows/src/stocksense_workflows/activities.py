"""Temporal activities: every side effect the workflows need (PHASE-06 §6.1-6.2).

Activities are where I/O happens, so a retry re-runs only the failed step. Each one is idempotent
on its own: forecasts, beliefs and evidence are keyed by deterministic ids, and the analysis report
is an upsert on the workflow id. A retried activity therefore cannot duplicate evidence or reports.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from stocksense_agents.facts import belief_facts
from stocksense_agents.narrator import Fact, narrate
from stocksense_auditor.beliefs import load_histories
from stocksense_auditor.eod import load_production, run_eod, symbols_with_daily_bars
from stocksense_auditor.reconciliation import reconcile_positions
from stocksense_auditor.sentinel_job import run_sentinel
from stocksense_clock import IST, LiveClock, load_holidays
from stocksense_config import Settings
from stocksense_data_access import (
    AnalysisReportsRepository,
    BarsRepository,
    BeliefHotCopy,
    BeliefRepository,
    PostgresPool,
    RedisClient,
    TradingRepository,
)
from stocksense_events import EventProducer
from stocksense_llm_client import LLMGateway, OpenAICompatibleProvider
from stocksense_price_scout.main import build_client, load_universe
from stocksense_price_scout.refresh import RefreshResult, refresh_daily
from stocksense_tenancy import TenantContext
from stocksense_trading.platform_switch import read_platform_switch
from temporalio import activity
from temporalio.exceptions import ApplicationError

from stocksense_workflows.paths import PRODUCTION_PATH, REPORTS_DIR


@dataclass(frozen=True)
class AnalysisRequest:
    workflow_id: str
    symbol: str
    horizon: int
    snapshot_date: str  # ISO date; the belief snapshot the analysis is about
    tenant_id: str  # the tenant that asked; the report is stored under it


def _settings() -> Settings:
    return Settings()


def _gateway(settings: Settings, clock: LiveClock) -> LLMGateway | None:
    if not settings.llm_base_url or not settings.llm_model:
        return None
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    price = (settings.llm_price_input_per_million_usd, settings.llm_price_output_per_million_usd)
    return LLMGateway(
        OpenAICompatibleProvider(settings.llm_base_url, key, price_per_million_tokens=price),
        clock=clock,
        daily_budget_usd=settings.llm_daily_budget_usd or 0.0,
        price_per_million_tokens=price,
    )


async def _refresh_recent_bars(now: datetime, as_of: date) -> RefreshResult:
    """Log in to the broker and pull the recent daily bars for the universe."""
    settings = _settings()
    pool = PostgresPool(settings.postgres_dsn)
    await pool.open()
    try:
        client, _window = await asyncio.to_thread(build_client, settings, now)
        universe = await load_universe(pool, "nifty50", now)
        return await refresh_daily(client, pool, universe, as_of=as_of, now=now)
    finally:
        await pool.close()


@activity.defn(name="refresh_daily_bars")
async def refresh_daily_bars(as_of_iso: str | None) -> dict[str, Any]:
    """Pull the day's daily bars from the broker before the end-of-day cycle forecasts from them.

    The broker publishes a session's daily candle some time after the close, so a thin result is
    not a failure of the run but of timing: it raises a retryable error and Temporal tries again
    after a back-off (see the workflow's retry policy), instead of forecasting from yesterday's data
    and calling it today's. Weekends and holidays are a clean no-op.
    """
    clock = LiveClock()
    now = clock.now()
    as_of = date.fromisoformat(as_of_iso) if as_of_iso else now.astimezone(IST).date()
    if as_of.weekday() >= 5 or as_of in load_holidays():
        # Nothing to forecast. But this is the only job that pulls daily bars, and the schedule
        # starts it with no date, so a run delayed by the stack being off (the one case where the
        # date it lands on is wrong) can fall on a closed day. For that undated run, heal the
        # sessions missed in the meantime: the short look-back skips bars already stored. A run for
        # an explicit date is a deliberate request and stays a clean no-op with no broker login.
        # The heal is best-effort: it never fails the run, or Temporal would retry a no-op
        # for hours.
        skipped: dict[str, Any] = {"as_of": as_of.isoformat(), "skipped": "not a trading day"}
        if as_of_iso is None:
            try:
                healed = await _refresh_recent_bars(now, as_of)
                skipped["healed"] = healed.written
            except Exception as error:  # noqa: BLE001 - reported in the result, never raised
                skipped["healed"] = 0
                skipped["heal_error"] = f"{type(error).__name__}: {error}"
        return skipped

    result = await _refresh_recent_bars(now, as_of)
    summary = {
        "as_of": as_of.isoformat(),
        "universe": result.universe,
        "with_bar": result.with_bar_today,
        "written": result.written,
        "failed": list(result.failed),
    }
    if not result.ready:
        raise ApplicationError(
            f"only {result.with_bar_today} of {result.universe} symbols have a daily bar for "
            f"{as_of}; the broker may not have published it yet",
            summary,
        )
    return summary


@activity.defn(name="run_eod_for_day")
async def run_eod_for_day(as_of_iso: str | None) -> dict[str, Any]:
    """The end-of-day cycle for one trading day. Weekends and holidays are skipped, so a
    scheduled run on a closed day is a clean no-op."""
    clock = LiveClock()
    as_of = date.fromisoformat(as_of_iso) if as_of_iso else clock.now().astimezone(IST).date()
    holidays = load_holidays()
    if as_of.weekday() >= 5 or as_of in holidays:
        return {"as_of": as_of.isoformat(), "skipped": "not a trading day"}

    settings = _settings()
    # Single-user bridge: the tenant-scoped steps (Sentinel, reconciliation) run for the owner
    # workspace. Fan-out over every active tenant is REMAINING-WORK G-05 / A-27.
    ctx = settings.owner_context()
    pool = PostgresPool(settings.postgres_dsn)
    await pool.open()
    try:
        symbols = await symbols_with_daily_bars(pool)
        histories = await load_histories(
            BarsRepository(pool), symbols, until=clock.now() + timedelta(days=1)
        )
        redis = RedisClient(settings.redis_url)
        # A real producer, so the day's evidence, fit and forecasts reach the live belief engine
        # and everything else listening. The bus being down must not stop the day's cycle, which
        # writes the ledger first: fall back to no events and say so.
        producer: EventProducer | None = EventProducer(
            settings.kafka_bootstrap_servers, "auditor", clock
        )
        try:
            assert producer is not None
            await producer.start()
        except Exception:  # noqa: BLE001
            activity.logger.exception("eod_event_bus_unavailable")
            producer = None
        try:
            summary = await run_eod(
                as_of,
                pool=pool,
                holidays=holidays,
                production=load_production(PRODUCTION_PATH),
                producer=producer,
                report_dir=REPORTS_DIR,
                known_time=clock.now(),
                origin="live",
                histories=histories,
                belief_hot_copy=BeliefHotCopy(redis),
            )
            sentinel = await run_sentinel(pool, ctx, clock.now(), redis)
        finally:
            if producer is not None:
                await producer.stop()
            await redis.close()
        reconciliation = await reconcile_positions(TradingRepository(pool), ctx, clock.now())
    finally:
        await pool.close()
    return {
        "as_of": as_of.isoformat(),
        "issued": summary.issued,
        "resolved": summary.resolved,
        "beliefs": summary.beliefs,
        "drift_signals": len(summary.drift),
        "failed": len(summary.failed),
        "alerts": sentinel["alerts"],
        "reconciliation_mismatches": len(reconciliation),
    }


@activity.defn(name="propose_trades_for_day")
async def propose_trades_for_day(as_of_iso: str) -> dict[str, Any]:
    """Turn the day's beliefs into risk-checked proposals for the owner workspace (see the note in
    `run_eod_for_day`). Returns the tenant and the ids awaiting approval, so the workflow can start
    each approval workflow for the right tenant."""
    from stocksense_auditor.trading_job import propose_trades

    settings = _settings()
    ctx = settings.owner_context()
    pool = PostgresPool(settings.postgres_dsn)
    await pool.open()
    redis = RedisClient(settings.redis_url)
    try:
        platform = await read_platform_switch(redis)  # unreadable counts as halted
        created = await propose_trades(pool, ctx, LiveClock().now(), platform=platform)
    finally:
        await redis.close()
        await pool.close()
    return {"tenant_id": str(ctx.tenant_id), "proposal_ids": [c.proposal_id for c in created]}


@activity.defn(name="gather_belief_facts")
async def gather_belief_facts(request: AnalysisRequest) -> list[str]:
    pool = PostgresPool(_settings().postgres_dsn)
    await pool.open()
    try:
        rows = await BeliefRepository(pool).latest_beliefs(request.symbol)
    finally:
        await pool.close()
    matching = [r for r in rows if r["horizon"] == request.horizon]
    if not matching:
        return []
    return [
        f.text for f in belief_facts(matching[0], horizon=request.horizon, symbol=request.symbol)
    ]


@activity.defn(name="narrate_analysis")
async def narrate_analysis(request: AnalysisRequest, fact_texts: list[str]) -> dict[str, Any]:
    """Phrase the facts. Budget exhaustion is reported as a labelled partial result, with the
    deterministic summary still returned, so the run completes rather than failing."""
    settings = _settings()
    clock = LiveClock()
    facts = [Fact(fact_id=f"F{i + 1}", text=t) for i, t in enumerate(fact_texts)]
    gateway = _gateway(settings, clock)
    narrative = await narrate(facts, gateway=gateway, model=settings.llm_model or "")
    source = narrative.source
    reasons = list(narrative.reasons)
    if any("BudgetExceeded" in r for r in reasons):
        source = "partial"
        reasons.append("the daily model budget ran out; this is the deterministic summary")
    return {"text": narrative.text, "source": source, "reasons": reasons, "facts": fact_texts}


@activity.defn(name="save_analysis_report")
async def save_analysis_report(
    request: AnalysisRequest, stages: list[str], result: dict[str, Any]
) -> None:
    pool = PostgresPool(_settings().postgres_dsn)
    await pool.open()
    try:
        await AnalysisReportsRepository(pool).save(
            TenantContext.for_system(uuid.UUID(request.tenant_id)),
            workflow_id=request.workflow_id,
            symbol=request.symbol,
            horizon=request.horizon,
            snapshot_date=date.fromisoformat(request.snapshot_date),
            stages=stages,
            narrative=result["text"],
            answer_source=result["source"],
            reasons=result["reasons"],
            facts=result["facts"],
        )
    finally:
        await pool.close()


__all__ = [
    "AnalysisRequest",
    "gather_belief_facts",
    "narrate_analysis",
    "propose_trades_for_day",
    "run_eod_for_day",
    "save_analysis_report",
]
