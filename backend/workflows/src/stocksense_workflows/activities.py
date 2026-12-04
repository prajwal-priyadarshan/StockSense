"""Temporal activities: every side effect the workflows need (PHASE-06 §6.1-6.2).

Activities are where I/O happens, so a retry re-runs only the failed step. Each one is idempotent
on its own: forecasts, beliefs and evidence are keyed by deterministic ids, and the analysis report
is an upsert on the workflow id. A retried activity therefore cannot duplicate evidence or reports.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Any

from stocksense_agents.analysts import ANALYSTS
from stocksense_agents.base import AgentReport, EvidenceItem, SourceRef, run_analyst
from stocksense_agents.facts import belief_facts
from stocksense_agents.narrator import Fact, narrate
from stocksense_agents.numbers import unsupported_numbers
from stocksense_agents.review import review_reports
from stocksense_agents.skeptic_llm import critique_narrative
from stocksense_auditor.agents_job import context_for, load_inputs, market_view, report_row
from stocksense_auditor.beliefs import load_histories
from stocksense_auditor.eod import (
    catch_up,
    load_production,
    run_eod,
    run_origin,
    symbols_with_daily_bars,
)
from stocksense_auditor.sentinel_job import run_sentinel
from stocksense_clock import (
    IST,
    LiveClock,
    load_holidays,
    sessions_between,
    trading_session_window,
)
from stocksense_config import Settings
from stocksense_data_access import (
    AnalysisReportsRepository,
    BarsRepository,
    BeliefHotCopy,
    BeliefRepository,
    PostgresPool,
    RedisClient,
)
from stocksense_data_access.agent_reports_repo import AgentReportsRepository
from stocksense_data_access.pipeline_runs_repo import PipelineRunsRepository, StepRecorder
from stocksense_events import EventProducer
from stocksense_llm_client import (
    NO_ENDPOINT,
    LLMGateway,
    OpenAICompatibleProvider,
    recorder_for,
)
from stocksense_news_scout.collect import collect_news
from stocksense_price_scout.main import build_client, load_universe
from stocksense_price_scout.refresh import RefreshResult, refresh_daily
from stocksense_tenancy import TenantContext
from temporalio import activity
from temporalio.exceptions import ApplicationError

from stocksense_workflows.paths import PRODUCTION_PATH, REPORTS_DIR

MAX_FLAGS = 3  # advisory concerns kept from the model's reading of a report
MAX_FLAG_CHARS = 300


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
    if not settings.llm_model or not (settings.llm_base_url or settings.llm_replay):
        return None
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    price = (settings.llm_price_input_per_million_usd, settings.llm_price_output_per_million_usd)
    return LLMGateway(
        OpenAICompatibleProvider(
            settings.llm_base_url or NO_ENDPOINT, key, price_per_million_tokens=price
        ),
        clock=clock,
        daily_budget_usd=settings.llm_daily_budget_usd or 0.0,
        price_per_million_tokens=price,
        recorder=recorder_for(settings.llm_record_path),
        replay=settings.llm_replay,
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


@asynccontextmanager
async def _recording(as_of: date, clock: LiveClock) -> AsyncIterator[StepRecorder]:
    """A recorder for the day's steps, on its own small pool. If the database cannot be opened the
    steps still run, unrecorded: a record describes a step and must never be why it fails."""
    pool = PostgresPool(_settings().postgres_dsn)
    try:
        await pool.open()
    except Exception:  # noqa: BLE001 - the step itself will report a database it needs
        activity.logger.exception("pipeline_record_store_unavailable")
        yield StepRecorder.silent(as_of)
        return
    try:
        yield StepRecorder(PipelineRunsRepository(pool), as_of, clock.now)
    finally:
        await pool.close()


@activity.defn(name="refresh_daily_bars")
async def refresh_daily_bars(as_of_iso: str | None, scheduled: bool = False) -> dict[str, Any]:
    """Pull the day's daily bars from the broker before the end-of-day cycle forecasts from them.

    The broker publishes a session's daily candle some time after the close, so a thin result is
    not a failure of the run but of timing: it raises a retryable error and Temporal tries again
    after a back-off (see the workflow's retry policy), instead of forecasting from yesterday's data
    and calling it today's. Weekends and holidays are a clean no-op. `scheduled` says the date
    came from the schedule rather than from a person.
    """
    clock = LiveClock()
    now = clock.now()
    as_of = date.fromisoformat(as_of_iso) if as_of_iso else now.astimezone(IST).date()
    async with _recording(as_of, clock) as recorder, recorder.step("refresh_bars") as step:
        if as_of.weekday() >= 5 or as_of in load_holidays():
            # Nothing to forecast. But this is the only job that pulls daily bars, so a scheduled
            # run (or an undated one) on a closed day heals the sessions missed in the meantime:
            # the short look-back skips bars already stored. A run for a date a person asked for
            # stays a clean no-op with no broker login. The heal is best-effort: it never fails
            # the run, or Temporal would retry a no-op for hours.
            step.skip("not a trading day")
            skipped: dict[str, Any] = {"as_of": as_of.isoformat(), "skipped": "not a trading day"}
            if as_of_iso is None or scheduled:
                try:
                    healed = await _refresh_recent_bars(now, now.astimezone(IST).date())
                    skipped["healed"] = step.counts["healed"] = healed.written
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
            "restated": list(result.restated),
        }
        step.counts.update(summary)
        if not result.ready:
            raise ApplicationError(
                f"only {result.with_bar_today} of {result.universe} symbols have a daily bar for "
                f"{as_of}; the broker may not have published it yet",
                summary,
            )
        return summary


@activity.defn(name="collect_news_for_day")
async def collect_news_for_day(as_of_iso: str) -> dict[str, Any]:
    """Read the feeds and the new documents before the analysts look, so today's announcements
    are in today's reports."""
    clock = LiveClock()
    settings = _settings()
    pool = PostgresPool(settings.postgres_dsn)
    await pool.open()
    try:
        recorder = StepRecorder(
            PipelineRunsRepository(pool), date.fromisoformat(as_of_iso), clock.now
        )
        async with recorder.step("news") as step:
            result = await collect_news(settings, pool, clock)
            if "skipped" in result:
                step.skip(result["skipped"])
            else:
                step.counts.update({k: v for k, v in result.items() if k != "feeds"})
    finally:
        await pool.close()
    return result


@activity.defn(name="run_eod_for_day")
async def run_eod_for_day(as_of_iso: str | None) -> dict[str, Any]:
    """The end-of-day cycle for one trading day. Weekends and holidays are skipped, so a
    scheduled run on a closed day is a clean no-op.

    A run picked up after a later session has already closed is labelled a backfill, with that
    day's close as its known time, and publishes nothing: it must not pass as a live forecast.
    """
    clock = LiveClock()
    as_of = date.fromisoformat(as_of_iso) if as_of_iso else clock.now().astimezone(IST).date()
    holidays = load_holidays()
    window = trading_session_window(as_of, holidays)
    if window is None:
        return {"as_of": as_of.isoformat(), "skipped": "not a trading day"}

    settings = _settings()
    pool = PostgresPool(settings.postgres_dsn)
    await pool.open()
    try:
        recorder = StepRecorder(PipelineRunsRepository(pool), as_of, clock.now)
        symbols = await symbols_with_daily_bars(pool)
        histories = await load_histories(
            BarsRepository(pool), symbols, until=clock.now() + timedelta(days=1)
        )
        production = load_production(PRODUCTION_PATH)
        # Sessions missed while the machine or the worker was off are issued first, oldest first,
        # so the record has no holes and today's fit sees every matured outcome.
        async with recorder.step("catch_up") as step:
            caught_up = await catch_up(
                as_of, pool=pool, holidays=holidays, production=production, histories=histories
            )
            step.counts["sessions"] = [d.isoformat() for d in caught_up]
        origin = run_origin(as_of, {d for h in histories.values() for d in h.dates})
        live = origin == "live"
        redis = RedisClient(settings.redis_url)
        # A real producer, so the day's evidence, fit and forecasts reach the live belief engine
        # and everything else listening. The bus being down must not stop the day's cycle, which
        # writes the ledger first: fall back to no events and say so.
        producer: EventProducer | None = None
        if live:
            producer = EventProducer(settings.kafka_bootstrap_servers, "auditor", clock)
            try:
                await producer.start()
            except Exception:  # noqa: BLE001
                activity.logger.exception("eod_event_bus_unavailable")
                producer = None
        try:
            summary = await run_eod(
                as_of,
                pool=pool,
                holidays=holidays,
                production=production,
                producer=producer,
                report_dir=REPORTS_DIR if live else None,
                known_time=clock.now() if live else window[1],
                origin=origin,
                histories=histories,
                belief_hot_copy=BeliefHotCopy(redis) if live else None,
                recorder=recorder,
            )
        finally:
            if producer is not None:
                await producer.stop()
            await redis.close()
    finally:
        await pool.close()
    return {
        "as_of": as_of.isoformat(),
        "origin": origin,
        "issued": summary.issued,
        "resolved": summary.resolved,
        "beliefs": summary.beliefs,
        "drift_signals": len(summary.drift),
        "failed": len(summary.failed),
        "caught_up": [d.isoformat() for d in caught_up],
    }


@activity.defn(name="run_alerts_for_day")
async def run_alerts_for_day(as_of_iso: str) -> dict[str, Any]:
    """The owner workspace's alert rules, run against the day's beliefs."""
    clock = LiveClock()
    settings = _settings()
    ctx = settings.owner_context()
    pool = PostgresPool(settings.postgres_dsn)
    await pool.open()
    redis = RedisClient(settings.redis_url)
    try:
        recorder = StepRecorder(
            PipelineRunsRepository(pool), date.fromisoformat(as_of_iso), clock.now
        )
        async with recorder.step("alerts") as step:
            sentinel = await run_sentinel(pool, ctx, clock.now(), redis)
            step.counts["alerts"] = sentinel["alerts"]
    finally:
        await redis.close()
        await pool.close()
    return {"alerts": sentinel["alerts"]}


@activity.defn(name="pin_snapshot")
async def pin_snapshot(request: AnalysisRequest) -> dict[str, Any]:
    """Fix the day every analyst looks at: the newest session with data for the universe."""
    clock = LiveClock()
    now = clock.now()
    pool = PostgresPool(_settings().postgres_dsn)
    await pool.open()
    try:
        latest = await BarsRepository(pool).latest_session(now)
    finally:
        await pool.close()
    if latest is None:
        raise ApplicationError("no daily data to analyse", non_retryable=True)
    today = now.astimezone(IST).date()
    behind = sessions_between(latest, today - timedelta(days=1), load_holidays())
    return {"data_through": latest.isoformat(), "sessions_behind": behind}


@activity.defn(name="run_agent")
async def run_agent(request: AnalysisRequest, agent: str, data_through: str) -> dict[str, Any]:
    """One analyst on the requested stock as of the pinned day; its report is stored."""
    analyst = next((a for a in ANALYSTS if a.name == agent), None)
    if analyst is None:
        raise ApplicationError(f"no analyst called {agent}", non_retryable=True)
    clock = LiveClock()
    as_of = date.fromisoformat(data_through)
    pool = PostgresPool(_settings().postgres_dsn)
    await pool.open()
    try:
        histories = await load_histories(
            BarsRepository(pool),
            await symbols_with_daily_bars(pool),
            until=clock.now() + timedelta(days=1),
        )
        history = histories.get(request.symbol)
        if history is None:
            raise ApplicationError(f"no price history for {request.symbol}", non_retryable=True)
        inputs = await load_inputs(pool, as_of, request.symbol)
        context = context_for(request.symbol, as_of, history, market_view(histories), inputs)
        report = await asyncio.to_thread(run_analyst, analyst, context)
        row = report_row(report, clock.now())
        await AgentReportsRepository(pool).save_many([row])
    finally:
        await pool.close()
    return {
        "agent": report.agent,
        "scored": analyst.scored,
        "status": report.status,
        "stance": report.stance,
        "summary": report.summary,
        "as_of": data_through,
        "evidence": row["evidence"],
        "metrics": row["metrics"],
    }


async def _latest_belief(symbol: str, horizon: int) -> dict[str, Any] | None:
    pool = PostgresPool(_settings().postgres_dsn)
    await pool.open()
    try:
        rows = await BeliefRepository(pool).latest_beliefs(symbol)
    finally:
        await pool.close()
    return next((r for r in rows if r["horizon"] == horizon), None)


@activity.defn(name="skeptic_review")
async def skeptic_review(
    request: AnalysisRequest, reports: list[dict[str, Any]], sessions_behind: int
) -> list[dict[str, str]]:
    """The Skeptic's code checks on what the analysts and the belief say."""
    belief = await _latest_belief(request.symbol, request.horizon)
    parsed = [_parsed_report(request, r) for r in reports]
    found = review_reports(parsed, belief, sessions_behind=sessions_behind, horizon=request.horizon)
    return [asdict(c) for c in found]


def _parsed_report(request: AnalysisRequest, report: dict[str, Any]) -> AgentReport:
    """An analyst's report as it travelled through the workflow, back as far as a review needs."""
    return AgentReport(
        report["agent"],
        request.symbol,
        date.fromisoformat(request.snapshot_date),
        report["status"],
        report["stance"],
        report["summary"],
        tuple(
            EvidenceItem(
                item["evidence_key"],
                item["description"],
                item["direction"],
                item["strength"],
                item["half_life_sessions"],
                date.fromisoformat(item["day"]),
                item["age_sessions"],
                tuple(SourceRef(**source) for source in item["sources"]),
            )
            for item in report.get("evidence", [])
        ),
        report.get("metrics", {}),
    )


@activity.defn(name="critique_report")
async def critique_report(narrative: str, fact_texts: list[str]) -> list[dict[str, str]]:
    """A second reading of the narrative by the model, as advice only. It changes no number; a
    concern quoting a number the facts do not hold is dropped."""
    settings = _settings()
    facts = "\n".join(fact_texts)
    result = await critique_narrative(
        narrative,
        facts,
        gateway=_gateway(settings, LiveClock()),
        model=settings.llm_model or "",
    )
    kept = [f for f in result.flags if not unsupported_numbers(f, f"{facts}\n{narrative}")]
    return [
        {"check": "model_review", "severity": "note", "rationale": flag[:MAX_FLAG_CHARS]}
        for flag in kept[:MAX_FLAGS]
    ]


@activity.defn(name="read_belief_facts")
async def read_belief_facts(request: AnalysisRequest) -> list[str]:
    """The belief engine's current view, as numbered facts. Analysis never recomputes a belief:
    the engine owns it, so the report and the screens cannot disagree."""
    belief = await _latest_belief(request.symbol, request.horizon)
    if belief is None:
        return []
    return [f.text for f in belief_facts(belief, horizon=request.horizon, symbol=request.symbol)]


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
            agents=result.get("agents", []),
            challenges=result.get("challenges", []),
        )
    finally:
        await pool.close()


__all__ = [
    "AnalysisRequest",
    "collect_news_for_day",
    "pin_snapshot",
    "read_belief_facts",
    "run_agent",
    "skeptic_review",
    "critique_report",
    "narrate_analysis",
    "run_alerts_for_day",
    "run_eod_for_day",
    "save_analysis_report",
]
