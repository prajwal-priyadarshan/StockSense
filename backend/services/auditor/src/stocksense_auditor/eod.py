"""The end-of-day cycle (PHASE-03 §6.7-6.8, PHASE-04 beliefs): issue, believe, resolve, aggregate,
detect drift.

Runs once per trading day after the close, as a plain scheduled job. Phase 06 moves it into a
Temporal workflow. Each step is idempotent: issuing is keyed by a deterministic forecast id,
resolving only touches open rows, and drift events are only emitted for signals that exist on the
day the job runs.

Daily closes come from `market.bars_1d`. A forecast issued on date D uses closes up to and
including D. It resolves on its maturity date, the `h`-th trading day after D, once that close is
in the database.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from stocksense_clock import IST, trading_session_window
from stocksense_data_access import BarsRepository, ForecastsRepository, PostgresPool
from stocksense_data_access.agent_reports_repo import AgentReportsRepository
from stocksense_data_access.belief_hot_copy import BeliefHotCopy
from stocksense_data_access.belief_repo import EvidenceRow
from stocksense_data_access.news_repo import NewsRepository
from stocksense_data_access.pipeline_runs_repo import StepRecorder
from stocksense_domain import Symbol, latest_price_jump
from stocksense_events import EventProducer
from stocksense_quant.auditor import (
    ALL_HISTORY,
    NOMINAL,
    DriftSignal,
    GroupSummary,
    PairedSummary,
    ResolvedRecord,
    detect_coverage_drift,
    paired_summaries,
    rolling_summaries,
)
from stocksense_quant.forecaster import (
    IssuedForecast,
    issue_forecast,
    production_models,
    resolve_forecast,
)
from stocksense_quant.market_regime import MarketRegime, current_regime
from stocksense_schemas import (
    DriftDetectedPayload,
    EvidenceCreatedPayload,
    ForecastResolvedPayload,
    ReliabilityUpdatedPayload,
)

from stocksense_auditor.agents_job import analyse_universe, news_feed, report_row
from stocksense_auditor.beliefs import BELIEF_MODEL, SymbolHistory, run_beliefs_for_day
from stocksense_auditor.forecast_io import from_stored, issued_payload, to_new

Origin = Literal["live", "backfill"]
HORIZONS: tuple[int, ...] = (1, 5, 20)
MIN_HISTORY = 60  # closes before a symbol is issued; shorter series give unstable fits
ROLLING_WINDOWS: tuple[int, ...] = (20, 60, 250)
CALIBRATION_WINDOW = 60  # sessions over which the production model's coverage is checked
CALIBRATION_TOLERANCE = 0.05
_HISTORY_START = datetime(2000, 1, 1, tzinfo=UTC)


@dataclass
class EodSummary:
    as_of: date
    issued: int = 0
    beliefs: int = 0
    no_edge: int = 0
    skipped_short_history: int = 0
    failed: list[str] = field(default_factory=list)
    resolved: int = 0
    pending_maturity: int = 0
    drift: list[DriftSignal] = field(default_factory=list)
    summaries: Mapping[tuple[str, int, int], GroupSummary] = field(default_factory=dict)
    comparisons: Sequence[PairedSummary] = ()
    regime: MarketRegime | None = None
    report_path: Path | None = None


def load_production(path: Path) -> dict[int, str]:
    """Which model is in production for each horizon. Refuses models that cannot be issued
    in-process, so a bad edit fails at startup and not in the middle of an issue run."""
    raw: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    production = {int(h): model for h, model in raw.items()}
    allowed = set(production_models())
    for horizon in HORIZONS:
        if production.get(horizon) not in allowed:
            raise ValueError(
                f"horizon {horizon} needs a production model in {sorted(allowed)}, "
                f"got {production.get(horizon)!r}"
            )
    return production


async def load_daily_closes(
    bars: BarsRepository, symbols: Sequence[str], *, until: datetime
) -> dict[str, dict[date, float]]:
    """Every daily close per symbol up to `until`, keyed by IST trading date."""
    out: dict[str, dict[date, float]] = {}
    for symbol in symbols:
        rows = await bars.read_bars("1d", Symbol(symbol), _HISTORY_START, until)
        out[symbol] = {bar.bar_start.astimezone(IST).date(): float(bar.close) for bar in rows}
    return out


async def symbols_with_daily_bars(pool: PostgresPool) -> list[str]:
    async with pool.connection() as conn:
        rows = await conn.fetch("SELECT DISTINCT symbol FROM market.bars_1d ORDER BY symbol")
    return [str(row["symbol"]) for row in rows]


MAX_CATCH_UP_SESSIONS = 30  # a longer outage is a manual backfill (`run_eod --backfill-from`)


def missed_sessions(
    session_dates: Iterable[date],
    *,
    last_issued: date | None,
    as_of: date,
    holidays: frozenset[date],
    limit: int = MAX_CATCH_UP_SESSIONS,
) -> list[date]:
    """Trading sessions that have closes but no issued forecasts: after `last_issued`, before
    `as_of`. With no forecast ever issued nothing is missed (history is built by a backfill)."""
    if last_issued is None:
        return []
    missed = sorted(
        {
            d
            for d in session_dates
            if last_issued < d < as_of and trading_session_window(d, holidays) is not None
        }
    )
    return missed[-limit:]


async def last_issue_date(pool: PostgresPool) -> date | None:
    async with pool.connection() as conn:
        value = await conn.fetchval("SELECT max(issue_date) FROM ledger.forecasts")
    return value if isinstance(value, date) else None


async def catch_up(
    as_of: date,
    *,
    pool: PostgresPool,
    holidays: frozenset[date],
    production: Mapping[int, str],
    histories: Mapping[str, SymbolHistory],
) -> list[date]:
    """Issue, believe and resolve every session missed since the last run, oldest first, before
    today's run. Each one is labelled a backfill with its own close as the known time, exactly as
    `run_eod --backfill-from` would, so a laptop that slept through a week heals itself."""
    session_dates = {d for history in histories.values() for d in history.dates}
    days = missed_sessions(
        session_dates, last_issued=await last_issue_date(pool), as_of=as_of, holidays=holidays
    )
    closes = {symbol: dict(zip(h.dates, h.closes, strict=True)) for symbol, h in histories.items()}
    for day in days:
        window = trading_session_window(day, holidays)
        assert window is not None  # missed_sessions keeps trading days only
        await run_eod(
            day,
            pool=pool,
            holidays=holidays,
            production=production,
            producer=None,
            report_dir=None,
            known_time=window[1],
            origin="backfill",
            closes=closes,
            histories=histories,
        )
    return days


def run_origin(as_of: date, session_dates: Iterable[date]) -> Origin:
    """A run for `as_of` is live until a later session has closed. After that its forecasts were
    not made before the next outcome was known, so they are a backfill."""
    return "backfill" if any(d > as_of for d in session_dates) else "live"


async def run_eod(
    as_of: date,
    *,
    pool: PostgresPool,
    holidays: frozenset[date],
    production: Mapping[int, str],
    producer: EventProducer | None,
    report_dir: Path | None,
    known_time: datetime,
    origin: Origin = "live",
    closes: Mapping[str, Mapping[date, float]] | None = None,
    histories: Mapping[str, SymbolHistory] | None = None,
    belief_hot_copy: BeliefHotCopy | None = None,
    recorder: StepRecorder | None = None,
) -> EodSummary:
    """Run one day's cycle. `known_time` is when this day's information became available: the
    live clock for a live run, or the issue session's close for a walk-forward backfill.
    Backfilled forecasts are scored but never feed live drift. Pass `histories` to also run the
    belief engine for the day, and `belief_hot_copy` to also refresh each belief's Redis hot copy
    (PHASE-04 §16 2026-10-13) - omitted for a backfill, since a backfill's beliefs are historical
    and must never overwrite what a live run computed for today. With a `recorder`, each step
    (forecasts, beliefs, resolve, calibration, report) leaves a row in the pipeline record."""
    store = ForecastsRepository(pool)
    summary = EodSummary(as_of=as_of)
    steps = recorder or StepRecorder.silent(as_of)

    if closes is None:
        closes = await load_daily_closes(
            BarsRepository(pool),
            await symbols_with_daily_bars(pool),
            until=known_time + timedelta(days=1),
        )

    async with steps.step("forecasts") as step:
        issued = await _issue(
            as_of, closes, store, holidays, production, producer, known_time, origin, summary
        )
        step.counts.update(issued=summary.issued, failed=len(summary.failed))
    summary.regime = current_regime(closes, as_of)
    if summary.regime is not None and belief_hot_copy is not None:
        # Live runs only (a backfill passes no hot copy), so a past day never overwrites today's.
        await belief_hot_copy.set_market_regime(
            {
                "label": summary.regime.label,
                "probability": f"{summary.regime.probability:.4f}",
                "as_of": summary.regime.as_of.isoformat(),
                "annualised_vol": f"{summary.regime.annualised_vol:.4f}",
            }
        )

    async with steps.step("beliefs") as step:
        if histories is None:
            step.skip("no price histories given")
        else:
            beliefs = await run_beliefs_for_day(
                as_of,
                histories=histories,
                production=issued,
                calibration_failing=await _calibration_failing(store, production),
                pool=pool,
                known_time=known_time,
                origin=origin,
                hot_copy=belief_hot_copy,
                on_evidence=(lambda rows: _publish_evidence(producer, rows)) if producer else None,
            )
            if producer is not None:
                await producer.publish(
                    "reliability.updated",
                    ReliabilityUpdatedPayload(
                        as_of=as_of,
                        weights={f"{src}:{h}": w for (src, h), w in beliefs.reliability.items()},
                        tau={str(h): t for h, t in beliefs.tempering.items()},
                        lr_table_version=beliefs.lr_table.version,
                    ),
                )
            summary.beliefs = beliefs.beliefs
            summary.no_edge = beliefs.no_edge
            for forecast in beliefs.forecasts:
                summary.issued += 1
                if producer is not None:
                    await producer.publish(
                        "forecast.issued", issued_payload(forecast), symbol=forecast.symbol
                    )
            step.counts.update(beliefs=summary.beliefs, no_edge=summary.no_edge)

    async with steps.step("agents") as step:
        if histories is None:
            step.skip("no price histories given")
        else:
            news = await news_feed(NewsRepository(pool), as_of)
            reports = analyse_universe(as_of, histories, news)
            await AgentReportsRepository(pool).save_many(
                [report_row(r, known_time) for r in reports]
            )
            step.counts.update(
                reports=len(reports),
                no_data=sum(1 for r in reports if r.status == "no_data"),
                failed=sum(1 for r in reports if r.status == "failed"),
            )

    async with steps.step("resolve") as step:
        await _resolve(as_of, closes, store, producer, known_time, summary)
        step.counts.update(resolved=summary.resolved, awaiting_close=summary.pending_maturity)
    async with steps.step("calibration") as step:
        await _aggregate(store, producer, summary)
        step.counts.update(drift_signals=len(summary.drift))

    if report_dir is not None:
        async with steps.step("report"):
            summary.report_path = write_report(summary, report_dir, prefix="live")
    # Written only when every step above finished: the app shows this as the last completed run.
    async with steps.step("cycle") as step:
        step.counts.update(issued=summary.issued, resolved=summary.resolved)
    return summary


async def _calibration_failing(
    store: ForecastsRepository, production: Mapping[int, str]
) -> dict[int, bool]:
    """Per horizon: has the production model's 80% coverage left tolerance over the recent
    window? Beliefs built on a miscalibrated model are flagged as no-edge."""
    records = [
        ResolvedRecord(
            model=row.model,
            horizon=row.horizon,
            maturity_date=row.maturity_date,
            hits={"50": row.covered_50, "80": row.covered_80, "90": row.covered_90},
            crps=row.crps,
            brier=row.brier,
            width_80=row.width_80,
        )
        for row in await store.resolved_rows()
    ]
    failing: dict[int, bool] = {}
    for horizon in HORIZONS:
        model = production[horizon]
        mine = [r for r in records if r.horizon == horizon and r.model == model]
        if not mine:
            failing[horizon] = False
            continue
        recent = rolling_summaries(mine, (CALIBRATION_WINDOW,))[
            (model, horizon, CALIBRATION_WINDOW)
        ]
        failing[horizon] = abs(recent.coverage["80"] - NOMINAL["80"]) > CALIBRATION_TOLERANCE
    return failing


async def _publish_evidence(producer: EventProducer, rows: list[EvidenceRow]) -> None:
    """One `evidence.created` per ledger row, with the ledger's own id, so the engine sees the
    same fact the ledger holds and a redelivery changes nothing."""
    for row in rows:
        await producer.publish(
            "evidence.created",
            EvidenceCreatedPayload(
                evidence_id=row.evidence_id,
                symbol=row.symbol,
                evidence_key=row.evidence_key,
                evidence_type=row.evidence_type,
                strength=row.strength,
                source=row.source,
                cluster_id=row.cluster_id,
                valid_date=row.valid_date,
                half_life_sessions=row.half_life_sessions,
            ),
            symbol=row.symbol,
        )


async def _issue(
    as_of: date,
    closes: Mapping[str, Mapping[date, float]],
    store: ForecastsRepository,
    holidays: frozenset[date],
    production: Mapping[int, str],
    producer: EventProducer | None,
    known_time: datetime,
    origin: Origin,
    summary: EodSummary,
) -> dict[tuple[str, int], IssuedForecast]:
    """Issue the production forecasts for every symbol with a close on `as_of`. Returns them
    keyed by (symbol, horizon), so the belief step can reuse the production quantiles."""
    issued_by_key: dict[tuple[str, int], IssuedForecast] = {}
    for symbol, by_date in closes.items():
        if as_of not in by_date:
            continue  # no close for today yet; nothing to issue from
        series = [by_date[d] for d in sorted(by_date) if d <= as_of]
        if len(series) < MIN_HISTORY:
            summary.skipped_short_history += 1
            continue
        for horizon in HORIZONS:
            model = production[horizon]
            try:
                issued = issue_forecast(symbol, series, as_of, horizon, model, holidays)
            except (ValueError, RuntimeError) as exc:
                summary.failed.append(f"{symbol} h={horizon} {model}: {exc}")
                continue
            issued_by_key[(symbol, horizon)] = issued
            inserted = await store.insert_forecast(
                to_new(issued, origin=origin, known_time=known_time)
            )
            if inserted:
                summary.issued += 1
                if producer is not None:
                    await producer.publish("forecast.issued", issued_payload(issued), symbol=symbol)
    return issued_by_key


async def _resolve(
    as_of: date,
    closes: Mapping[str, Mapping[date, float]],
    store: ForecastsRepository,
    producer: EventProducer | None,
    known_time: datetime,
    summary: EodSummary,
) -> None:
    for stored in await store.open_due(as_of):
        maturity_close = closes.get(stored.symbol, {}).get(stored.maturity_date)
        if maturity_close is None:
            summary.pending_maturity += 1  # close not backfilled yet; try again tomorrow
            continue
        # Both ends of the return come from the same series: after a split the stored history is
        # rewritten on the new scale, while the forecast still carries its old issue close.
        issued = from_stored(stored)
        issue_close = closes.get(stored.symbol, {}).get(stored.issue_date)
        if issue_close is not None:
            issued = replace(issued, issue_close=issue_close)
        series = closes.get(stored.symbol, {})
        window = sorted(d for d in series if stored.issue_date <= d <= stored.maturity_date)
        if latest_price_jump(window, [series[d] for d in window], lookback=len(window)):
            # The two ends are on different price scales until the provider restates history;
            # scoring now would record a crash that never happened.
            summary.pending_maturity += 1
            continue
        resolved = resolve_forecast(issued, maturity_close)
        s = resolved.score
        metrics: dict[str, Any] = {
            "covered_50": s.hits["50"],
            "covered_80": s.hits["80"],
            "covered_90": s.hits["90"],
            "crps": s.crps,
            "brier": resolved.brier,
            "log_score": resolved.log_score,
            "width_80": s.widths["80"],
        }
        await store.mark_resolved(
            stored.forecast_id,
            resolved.realised_return,
            resolved.realised_scenario.value,
            metrics,
            known_time,
        )
        summary.resolved += 1
        if producer is not None:
            await producer.publish(
                "forecast.resolved",
                ForecastResolvedPayload(
                    forecast_id=stored.forecast_id,
                    symbol=stored.symbol,
                    model=stored.model,
                    horizon=stored.horizon,
                    realised_return=resolved.realised_return,
                    realised_scenario=resolved.realised_scenario.value,
                    crps=s.crps,
                    brier=resolved.brier,
                    log_score=resolved.log_score,
                    covered_50=s.hits["50"],
                    covered_80=s.hits["80"],
                    covered_90=s.hits["90"],
                    width_80=s.widths["80"],
                ),
                symbol=stored.symbol,
            )


async def _aggregate(
    store: ForecastsRepository, producer: EventProducer | None, summary: EodSummary
) -> None:
    rows = await store.resolved_rows()
    records = [
        ResolvedRecord(
            model=row.model,
            horizon=row.horizon,
            maturity_date=row.maturity_date,
            hits={"50": row.covered_50, "80": row.covered_80, "90": row.covered_90},
            crps=row.crps,
            brier=row.brier,
            width_80=row.width_80,
            symbol=row.symbol,
        )
        for row in rows
    ]
    if not records:
        return
    live = [record for record, row in zip(records, rows, strict=True) if row.origin == "live"]
    windows = (*ROLLING_WINDOWS, ALL_HISTORY)
    summary.summaries = rolling_summaries(records, windows)
    summary.comparisons = paired_summaries(records, BELIEF_MODEL, windows)
    summary.drift = detect_coverage_drift(live) if live else []
    if producer is not None:
        for signal in summary.drift:
            await producer.publish(
                "drift.detected",
                DriftDetectedPayload(
                    model=signal.model,
                    horizon=signal.horizon,
                    level=signal.level,
                    coverage=signal.coverage,
                    windows=signal.windows,
                    as_of=signal.as_of,
                ),
            )


def _regime_line(regime: MarketRegime | None) -> str:
    if regime is None:
        return "not computed (too little history)"
    return (
        f"{regime.label} ({regime.probability:.0%}), 20-session volatility "
        f"{regime.annualised_vol:.0%} a year, over {regime.sessions} sessions to {regime.as_of}"
    )


def write_report(summary: EodSummary, report_dir: Path, prefix: str) -> Path:
    """Markdown calibration snapshot. Every figure is read from the ledger, not typed in."""
    lines = [
        f"# StockSense calibration snapshot, {summary.as_of.isoformat()}",
        "",
        f"- Issued today: {summary.issued}",
        f"- Beliefs today: {summary.beliefs} ({summary.no_edge} no-edge)",
        f"- Resolved today: {summary.resolved}",
        f"- Matured but awaiting a close: {summary.pending_maturity}",
        f"- Skipped (history under {MIN_HISTORY} sessions): {summary.skipped_short_history}",
        f"- Failed to issue: {len(summary.failed)}",
        f"- Market regime: {_regime_line(summary.regime)}",
        "",
        "## Rolling calibration",
        "",
        "Windows count trading sessions, not forecasts. Each row covers that model's own "
        "history, and the models started on different dates, so do not compare scores between "
        "rows. The comparison table below does that on identical forecasts.",
        "",
        "| Model | Horizon | Window | n | Cov 50% | Cov 80% | Cov 90% | Mean CRPS | Mean Brier |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for (model, horizon, window), g in sorted(summary.summaries.items()):
        label = "all" if window == ALL_HISTORY else str(window)
        lines.append(
            f"| {model} | {horizon} | {label} | {g.n} | {g.coverage['50']:.3f} | "
            f"{g.coverage['80']:.3f} | {g.coverage['90']:.3f} | {g.mean_crps:.6f} | "
            f"{g.mean_brier:.4f} |"
        )
    lines += [
        "",
        f"## `{BELIEF_MODEL}` against each model, identical forecasts",
        "",
        "Only forecasts both models made for the same symbol and maturity. Difference is belief "
        "Brier minus model Brier: negative means the belief did better. Quantiles are shared with "
        "the production model, so CRPS and coverage cannot differ.",
        "",
        "| Against | Horizon | Window | n | Sessions | Belief Brier | Model Brier | Difference "
        "| Sessions belief better |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for c in summary.comparisons:
        label = "all" if c.window == ALL_HISTORY else str(c.window)
        lines.append(
            f"| {c.baseline} | {c.horizon} | {label} | {c.n} | {c.sessions} | "
            f"{c.model_brier:.4f} | {c.baseline_brier:.4f} | {c.difference:+.4f} | "
            f"{c.sessions_better} |"
        )
    lines += ["", "## Drift", ""]
    if summary.drift:
        for signal in summary.drift:
            lines.append(
                f"- **{signal.model}, horizon {signal.horizon}**: 80% coverage "
                f"{signal.coverage:.3f} (nominal {NOMINAL['80']:.2f}) for {signal.windows} "
                "consecutive windows."
            )
    else:
        lines.append("No drift signal.")
    lines.append("")
    if summary.failed:
        lines += ["## Failures", ""] + [f"- {item}" for item in summary.failed] + [""]
    path = report_dir / f"{prefix}-{summary.as_of.isoformat()}.md"
    report_dir.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
