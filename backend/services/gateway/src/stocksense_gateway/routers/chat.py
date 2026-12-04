"""Chat (PHASE-05 §6.9): one session per conversation, and each message answered by streaming
Server-Sent Events.

Each message is routed by the Conductor. A question it cannot route safely gets a clarifying
question. A routed question gets facts from stored results, and the Narrator phrases them when a
model is configured. "Analyse X" starts a deep analysis and answers with the run to follow. The
answer streams as `token` events, then a `done` event carries the source and the facts it was
built from. Both the user's message and the answer are stored.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from stocksense_agents.analysts import ANALYSTS
from stocksense_agents.conductor import Route, classify_intent, route
from stocksense_agents.facts import (
    agent_facts,
    belief_facts,
    calibration_facts,
    forecast_facts,
    screener_facts,
    sessions,
)
from stocksense_agents.narrator import Fact, narrate, template_narrative
from stocksense_belief.labels import describe_key
from stocksense_clock import IST
from stocksense_data_access import MessageRow
from stocksense_quotas import Dimension

from stocksense_gateway.auth import require_writer
from stocksense_gateway.quota import spend
from stocksense_gateway.routers.calibration import calibration_windows
from stocksense_gateway.sse import sse_event

router = APIRouter()
logger = logging.getLogger(__name__)
TOKEN_WORDS = 6  # words per streamed token event
MAX_MESSAGE_CHARS = 1_000
# Mirrors stocksense_auditor.beliefs.STALE_CALENDAR_DAYS: the same threshold the belief engine
# itself uses to flag a day's data as stale (a close older than a long weekend means a feed gap).
STALE_CALENDAR_DAYS = 4


class SessionCreated(BaseModel):
    session_id: str


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


@router.post("/chat/sessions", response_model=SessionCreated, status_code=201)
async def create_session(request: Request) -> SessionCreated:
    state = request.app.state.app_state
    ctx = require_writer(request)
    session_id = await state.conversations_repo.create_session(ctx, ctx.user_id)
    return SessionCreated(session_id=str(session_id))


@router.post("/chat/sessions/{session_id}/messages")
async def post_message(session_id: str, body: MessageIn, request: Request) -> StreamingResponse:
    state = request.app.state.app_state
    ctx = require_writer(request)
    try:
        sid = uuid.UUID(session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="unknown session") from exc
    if not await state.conversations_repo.session_exists(ctx, sid, ctx.user_id):
        raise HTTPException(status_code=404, detail="unknown session")

    quota = await spend(request, ctx, Dimension.CHAT_TURNS)
    earlier = await state.conversations_repo.history(ctx, sid)
    last_symbol = next((m["symbol"] for m in reversed(earlier) if m.get("symbol")), None)
    await state.conversations_repo.append(ctx, sid, MessageRow(role="user", content=body.content))
    routed = await _route(state, body.content, last_symbol)
    run: dict[str, Any] | None = None
    reasons: tuple[str, ...] = ()
    facts: list[Fact] = []
    if routed.intent == "analyse" and routed.answerable:
        run, answer = await _analyse(request, state, ctx, routed)
        source = "analysis" if run else "unavailable"
    else:
        answer, facts, source, reasons = await _answer(state, routed)
    await state.conversations_repo.append(
        ctx,
        sid,
        MessageRow(
            role="assistant",
            content=answer,
            intent=routed.intent,
            symbol=routed.symbol,
            facts=[f.text for f in facts],
            answer_source=source,
            violations=list(reasons),
        ),
    )
    return StreamingResponse(
        _events(routed, answer, facts, source, reasons, quota, run),
        media_type="text/event-stream",
    )


async def _route(state: Any, content: str, last_symbol: str | None) -> Route:
    known = await state.known_symbols()
    routed = route(content, known, context_symbol=last_symbol)
    if not routed.unmatched or state.llm is None:
        return routed
    hint = await classify_intent(content, gateway=state.llm, model=state.settings.llm_model or "")
    if hint is None:
        return routed
    return route(content, known, context_symbol=last_symbol, intent_hint=hint)


async def _analyse(
    request: Request, state: Any, ctx: Any, routed: Route
) -> tuple[dict[str, Any] | None, str]:
    """Start a deep analysis. It counts against the same daily limit as the analysis page."""
    symbol = str(routed.symbol)
    await spend(request, ctx, Dimension.DEEP_ANALYSES)
    snapshot = state.clock.now().astimezone(IST).date()
    try:
        workflow_id = await state.start_analysis(ctx, symbol, routed.horizon, snapshot)
    except Exception:  # noqa: BLE001 - the workflow service being down is an answer, not a crash
        logger.warning("chat_analysis_not_started", exc_info=True)
        return None, f"I could not start an analysis of {symbol}: the analysis service is not up."
    run = {"workflow_id": workflow_id, "symbol": symbol, "horizon": routed.horizon}
    return run, (
        f"Started a deep analysis of {symbol} over {sessions(routed.horizon)}. "
        "Each agent reports as it finishes."
    )


async def _answer(state: Any, routed: Route) -> tuple[str, list[Fact], str, tuple[str, ...]]:
    if not routed.answerable:
        return (routed.clarify or "", [], "clarify", ())
    facts = await _facts(state, routed)
    staleness = await _stale_belief_reasons(state, routed)
    if not facts:
        if routed.intent == "screener":
            message = f"No names lean clearly at {sessions(routed.horizon)} right now."
        elif routed.intent == "calibration":
            message = "No resolved forecasts yet, so there is no calibration to report."
        elif routed.intent == "agent":
            message = (
                f"The {_agent_title(routed.agent)} has not looked at {routed.symbol} yet. "
                f'Say "analyse {routed.symbol}" to run it.'
            )
        else:
            message = (
                f"There is no {routed.intent} for {routed.symbol} "
                f"at {sessions(routed.horizon)} yet."
            )
        return (message, [], "unavailable", staleness)
    if routed.intent == "agent":
        # An agent's own words and quotes are shown as they are. The Narrator is written to
        # explain a belief, and asked to phrase these it added a story about one.
        return (template_narrative(facts), facts, "agent", staleness)
    narrative = await narrate(facts, gateway=state.llm, model=state.settings.llm_model or "")
    text = narrative.text
    if routed.advice:
        # Never a call: say so first, then show what the model believes.
        text = (
            "I can't tell you whether to buy or sell, and this is not investment advice. "
            "Here is what the model shows: " + text
        )
    return (text, facts, narrative.source, narrative.reasons + staleness)


# How old, in calendar days, the data behind an answer may be before the answer says so (F-42).
# The same four-day threshold as the belief engine's own for anything built from daily bars: a
# long weekend is fine, a longer gap means the feed or the end-of-day run has stalled. Calibration
# summarises resolved forecasts, which only change daily, so it gets a longer allowance.
STALENESS_DAYS = {
    "belief": STALE_CALENDAR_DAYS,
    "forecast": STALE_CALENDAR_DAYS,
    "evidence": STALE_CALENDAR_DAYS,
    "screener": STALE_CALENDAR_DAYS,
    "compare": STALE_CALENDAR_DAYS,
    "agent": STALE_CALENDAR_DAYS,
    "calibration": 7,
}


async def _data_date(state: Any, routed: Route) -> Any:
    """The date of the newest data an answer of this kind rests on, or None when unknown."""
    if routed.intent in {"belief", "evidence", "compare"}:
        symbols = [routed.symbol] if routed.symbol else list(routed.symbols)
        dates = []
        for symbol in symbols:
            rows = [
                r
                for r in await state.beliefs_repo.latest_beliefs(symbol)
                if r["horizon"] == routed.horizon
            ]
            dates += [r["issue_date"] for r in rows]
        return min(dates) if dates else None  # the stalest of the beliefs involved
    if routed.intent == "forecast" and routed.symbol:
        rows = [
            f
            for f in await state.forecasts_repo.latest_for_symbol(routed.symbol)
            if f.horizon == routed.horizon and f.model != "belief_v1"
        ]
        return max((f.issue_date for f in rows), default=None)
    if routed.intent == "agent":
        report = await _agent_report(state, routed)
        return report["as_of"] if report else None
    if routed.intent == "screener":
        rows = [
            r for r in await state.beliefs_repo.latest_beliefs() if r["horizon"] == routed.horizon
        ]
        return max((r["issue_date"] for r in rows), default=None)
    return None


async def _stale_belief_reasons(state: Any, routed: Route) -> tuple[str, ...]:
    """The fast-refresh hook (PHASE-06 §16 2026-10-13), for every question type: an answer older
    than its allowance states that fact and triggers a refresh (idempotent - safe to call on
    every stale question), rather than silently answering from stale data."""
    limit = STALENESS_DAYS.get(routed.intent or "")
    if limit is None:
        return ()
    newest = await _data_date(state, routed)
    if newest is None:
        return ()
    age_days = (state.clock.now().astimezone(IST).date() - newest).days
    if age_days <= limit:
        return ()
    workflow_id = await state.refresh_stale_belief()
    return (
        f"this {routed.intent} is {age_days} days old; a refresh has been triggered "
        f"({workflow_id})",
    )


def _agent_title(name: str | None) -> str:
    return next((a.title for a in ANALYSTS if a.name == name), f"{name} agent")


async def _agent_report(state: Any, routed: Route) -> dict[str, Any] | None:
    reports = await state.agent_reports.latest_for_symbol(routed.symbol)
    return next((r for r in reports if r["agent"] == routed.agent), None)


async def _facts(state: Any, routed: Route) -> list[Fact]:
    if routed.intent == "agent":
        report = await _agent_report(state, routed)
        if report is None:
            return []
        return agent_facts(report, title=_agent_title(routed.agent), symbol=str(routed.symbol))
    if routed.intent == "compare":
        facts: list[Fact] = []
        for symbol in routed.symbols:
            rows = await state.beliefs_repo.latest_beliefs(symbol)
            matching = [r for r in rows if r["horizon"] == routed.horizon]
            if matching:
                one = belief_facts(matching[0], horizon=routed.horizon, symbol=symbol)
                facts += [
                    Fact(fact_id=f"F{len(facts) + i + 1}", text=f.text) for i, f in enumerate(one)
                ]
        return facts
    if routed.intent == "belief" and routed.symbol:
        rows = await state.beliefs_repo.latest_beliefs(routed.symbol)
        matching = [r for r in rows if r["horizon"] == routed.horizon]
        return (
            belief_facts(matching[0], horizon=routed.horizon, symbol=routed.symbol)
            if matching
            else []
        )
    if routed.intent == "forecast" and routed.symbol:
        open_rows = await state.forecasts_repo.latest_for_symbol(routed.symbol)
        matching = [f for f in open_rows if f.horizon == routed.horizon and f.model != "belief_v1"]
        if not matching:
            return []
        forecast = matching[0]
        return forecast_facts(
            symbol=routed.symbol,
            horizon=routed.horizon,
            issue_close=forecast.issue_close,
            quantiles=forecast.quantiles,
            maturity=forecast.maturity_date.isoformat(),
        )
    if routed.intent == "evidence" and routed.symbol:
        rows = await state.beliefs_repo.latest_beliefs(routed.symbol)
        matching = [r for r in rows if r["horizon"] == routed.horizon]
        if not matching:
            return []
        return [
            Fact(fact_id=f"F{i + 1}", text=f'"{describe_key(key)}" carries weight {weight:.2f}.')
            for i, (key, weight) in enumerate(matching[0]["top_keys"][:5])
        ]
    if routed.intent == "screener":
        rows = [
            r
            for r in await state.beliefs_repo.latest_beliefs()
            if r["horizon"] == routed.horizon and not r["no_edge"]
        ]
        leaning = sorted(
            (r for r in rows if r["probabilities"]["rerate"] > r["probabilities"]["derate"]),
            key=lambda r: -(r["probabilities"]["rerate"] - r["probabilities"]["derate"]),
        )[:5]
        for row in leaning:
            row["score"] = row["probabilities"]["rerate"] - row["probabilities"]["derate"]
        return screener_facts(leaning, horizon=routed.horizon, side="re-rating")
    if routed.intent == "calibration":
        rows = await state.forecasts_repo.resolved_rows()
        return calibration_facts(calibration_windows(rows), model="belief_v1")
    return []


async def _events(
    routed: Route,
    answer: str,
    facts: list[Fact],
    source: str,
    reasons: tuple[str, ...],
    quota: dict[str, Any] | None = None,
    run: dict[str, Any] | None = None,
) -> AsyncIterator[bytes]:
    yield sse_event(
        "route", {"intent": routed.intent, "symbol": routed.symbol, "horizon": routed.horizon}
    )
    words = answer.split(" ")
    for start in range(0, len(words), TOKEN_WORDS):
        chunk = " ".join(words[start : start + TOKEN_WORDS])
        suffix = " " if start + TOKEN_WORDS < len(words) else ""
        yield sse_event("token", {"text": chunk + suffix})
    if quota is not None:
        yield sse_event("quota", quota)  # what is left today, so the client can show it
    yield sse_event(
        "done",
        {
            "source": source,
            "reasons": list(reasons),
            "facts": [f.text for f in facts],
            "analysis": run,
        },
    )
