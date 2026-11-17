"""Temporal activities: every side effect the workflows need (PHASE-06 §6.1-6.2).

Activities are where I/O happens, so a retry re-runs only the failed step. Each one is idempotent
on its own: forecasts, beliefs and evidence are keyed by deterministic ids, and the analysis report
is an upsert on the workflow id. A retried activity therefore cannot duplicate evidence or reports.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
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
from stocksense_llm_client import LLMGateway, OpenAICompatibleProvider
from stocksense_tenancy import TenantContext
from temporalio import activity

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
        try:
            summary = await run_eod(
                as_of,
                pool=pool,
                holidays=holidays,
                production=load_production(PRODUCTION_PATH),
                producer=None,
                report_dir=REPORTS_DIR,
                known_time=clock.now(),
                origin="live",
                histories=histories,
                belief_hot_copy=BeliefHotCopy(redis),
            )
            sentinel = await run_sentinel(pool, ctx, clock.now(), redis)
        finally:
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
    try:
        created = await propose_trades(pool, ctx, LiveClock().now())
    finally:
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
