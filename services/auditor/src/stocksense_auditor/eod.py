"""The end-of-day forecast cycle (PHASE-03 §6.7-6.8): issue, resolve, aggregate, detect drift.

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
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from stocksense_clock import IST
from stocksense_data_access import BarsRepository, ForecastsRepository, PostgresPool
from stocksense_data_access.forecasts_repo import NewForecast, StoredForecast
from stocksense_domain import Scenario, Symbol
from stocksense_events import EventProducer
from stocksense_quant.auditor import (
    ALL_HISTORY,
    NOMINAL,
    DriftSignal,
    GroupSummary,
    ResolvedRecord,
    detect_coverage_drift,
    rolling_summaries,
)
from stocksense_quant.forecaster import (
    IssuedForecast,
    issue_forecast,
    production_models,
    resolve_forecast,
)
from stocksense_schemas import DriftDetectedPayload, ForecastIssuedPayload, ForecastResolvedPayload

Origin = Literal["live", "backfill"]
HORIZONS: tuple[int, ...] = (1, 5, 20)
MIN_HISTORY = 60  # closes before a symbol is issued; shorter series give unstable fits
ROLLING_WINDOWS: tuple[int, ...] = (20, 60, 250)
_HISTORY_START = datetime(2000, 1, 1, tzinfo=UTC)


@dataclass
class EodSummary:
    as_of: date
    issued: int = 0
    skipped_short_history: int = 0
    failed: list[str] = field(default_factory=list)
    resolved: int = 0
    pending_maturity: int = 0
    drift: list[DriftSignal] = field(default_factory=list)
    summaries: Mapping[tuple[str, int, int], GroupSummary] = field(default_factory=dict)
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
) -> EodSummary:
    """Run one day's cycle. `known_time` is when this day's information became available: the
    live clock for a live run, or the issue session's close for a walk-forward backfill.
    Backfilled forecasts are scored but never feed live drift."""
    bars = BarsRepository(pool)
    store = ForecastsRepository(pool)
    summary = EodSummary(as_of=as_of)

    if closes is None:
        symbols = await symbols_with_daily_bars(pool)
        closes = await load_daily_closes(bars, symbols, until=known_time + timedelta(days=1))

    await _issue(as_of, closes, store, holidays, production, producer, known_time, origin, summary)
    await _resolve(as_of, closes, store, producer, known_time, summary)
    await _aggregate(store, producer, summary)

    if report_dir is not None:
        summary.report_path = write_report(summary, report_dir, prefix="live")
    return summary


async def symbols_with_daily_bars(pool: PostgresPool) -> list[str]:
    async with pool.connection() as conn:
        rows = await conn.fetch("SELECT DISTINCT symbol FROM market.bars_1d ORDER BY symbol")
    return [str(row["symbol"]) for row in rows]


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
) -> None:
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
            inserted = await store.insert_forecast(
                _to_new(issued, origin=origin, known_time=known_time)
            )
            if inserted:
                summary.issued += 1
                if producer is not None:
                    await producer.publish(
                        "forecast.issued", _issued_payload(issued), symbol=symbol
                    )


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
        issued = _from_stored(stored)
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
        )
        for row in rows
    ]
    if not records:
        return
    live = [record for record, row in zip(records, rows, strict=True) if row.origin == "live"]
    summary.summaries = rolling_summaries(records, (*ROLLING_WINDOWS, ALL_HISTORY))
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


def write_report(summary: EodSummary, report_dir: Path, prefix: str) -> Path:
    """Markdown calibration snapshot. Every figure is read from the ledger, not typed in."""
    lines = [
        f"# StockSense calibration snapshot, {summary.as_of.isoformat()}",
        "",
        f"- Issued today: {summary.issued}",
        f"- Resolved today: {summary.resolved}",
        f"- Matured but awaiting a close: {summary.pending_maturity}",
        f"- Skipped (history under {MIN_HISTORY} sessions): {summary.skipped_short_history}",
        f"- Failed to issue: {len(summary.failed)}",
        "",
        "## Rolling calibration",
        "",
        "Windows count trading sessions, not forecasts.",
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


def _to_new(issued: IssuedForecast, *, origin: Origin, known_time: datetime) -> NewForecast:
    return NewForecast(
        forecast_id=issued.forecast_id,
        symbol=issued.symbol,
        model=issued.model,
        horizon=issued.horizon,
        origin=origin,
        issued_known_time=known_time,
        issue_date=issued.issue_date,
        maturity_date=issued.maturity_date,
        issue_close=issued.issue_close,
        quantiles={str(t): v for t, v in issued.quantiles.items()},
        baseline_quantiles={str(t): v for t, v in issued.baseline_quantiles.items()},
        scenario_probs={k.value: v for k, v in issued.scenario_probs.items()},
        sigma_h=issued.sigma_h,
    )


def _from_stored(row: StoredForecast) -> IssuedForecast:
    return IssuedForecast(
        forecast_id=row.forecast_id,
        symbol=row.symbol,
        model=row.model,
        horizon=row.horizon,
        issue_date=row.issue_date,
        maturity_date=row.maturity_date,
        issue_close=row.issue_close,
        quantiles={float(k): v for k, v in row.quantiles.items()},
        baseline_quantiles={float(k): v for k, v in row.baseline_quantiles.items()},
        scenario_probs={Scenario(k): v for k, v in row.scenario_probs.items()},
        sigma_h=row.sigma_h,
    )


def _issued_payload(issued: IssuedForecast) -> ForecastIssuedPayload:
    return ForecastIssuedPayload(
        forecast_id=issued.forecast_id,
        symbol=issued.symbol,
        model=issued.model,
        horizon=issued.horizon,
        issue_date=issued.issue_date,
        maturity_date=issued.maturity_date,
        issue_close=issued.issue_close,
        quantiles={str(t): v for t, v in issued.quantiles.items()},
        baseline_quantiles={str(t): v for t, v in issued.baseline_quantiles.items()},
        scenario_probs={k.value: v for k, v in issued.scenario_probs.items()},
    )
