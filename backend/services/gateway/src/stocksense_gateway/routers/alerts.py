"""Alert rules and fired alerts (PHASE-06 §6.3). A rule is validated before it is stored, so a
malformed rule is rejected with a clear message instead of failing later inside the Sentinel."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from stocksense_alerts.sentinel import Rule
from stocksense_data_access.alerts_repo import RuleRow
from stocksense_quotas import Dimension

from stocksense_gateway.auth import require_writer
from stocksense_gateway.auth import tenant_of as ctx_of
from stocksense_gateway.quota import ensure_room

router = APIRouter()


class RuleIn(BaseModel):
    rule_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    expression: str = Field(min_length=3, max_length=120)
    severity: str = Field(default="warning", pattern="^(info|warning|critical)$")
    cooldown_hours: float = Field(default=24.0, ge=0.0, le=24.0 * 30)
    scope: str = Field(default="universe", pattern="^(universe|watchlist|holdings)$")


@router.post("/alert-rules", status_code=201)
async def create_rule(body: RuleIn, request: Request) -> dict[str, Any]:
    try:
        Rule.parse(
            body.rule_id,
            body.expression,
            severity=body.severity,  # type: ignore[arg-type]
            cooldown=timedelta(hours=body.cooldown_hours),
            scope=body.scope,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    state = request.app.state.app_state
    ctx = require_writer(request)
    await _ensure_rule_room(request, ctx, body.rule_id)
    await state.alerts_repo.save_rule(
        ctx,
        RuleRow(
            rule_id=body.rule_id,
            expression=body.expression,
            severity=body.severity,
            cooldown_seconds=int(body.cooldown_hours * 3600),
            scope=body.scope,
        ),
    )
    return {"rule_id": body.rule_id, "expression": body.expression}


async def _ensure_rule_room(request: Request, ctx: Any, rule_id: str) -> None:
    """A new rule needs room under the plan's limit; replacing an existing one does not."""
    existing = {r["rule_id"] for r in await request.app.state.app_state.alerts_repo.list_rules(ctx)}
    ensure_room(request, ctx, Dimension.ALERT_RULES, len(existing | {rule_id}))


def _validate(body: RuleIn) -> None:
    try:
        Rule.parse(
            body.rule_id,
            body.expression,
            severity=body.severity,  # type: ignore[arg-type]
            cooldown=timedelta(hours=body.cooldown_hours),
            scope=body.scope,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/alerts/rules")
async def list_rules(request: Request) -> list[dict[str, Any]]:
    state = request.app.state.app_state
    return [
        {
            "rule_id": r["rule_id"],
            "expression": r["expression"],
            "severity": r["severity"],
            "cooldown_hours": r["cooldown_seconds"] / 3600,
            "enabled": r["enabled"],
            "scope": r["scope"],
        }
        for r in await state.alerts_repo.list_rules(ctx_of(request))
    ]


class RuleUpdate(BaseModel):
    expression: str = Field(min_length=3, max_length=120)
    severity: str = Field(default="warning", pattern="^(info|warning|critical)$")
    cooldown_hours: float = Field(default=24.0, ge=0.0, le=24.0 * 30)
    scope: str = Field(default="universe", pattern="^(universe|watchlist|holdings)$")


@router.put("/alerts/rules/{rule_id}")
async def put_rule(rule_id: str, body: RuleUpdate, request: Request) -> dict[str, Any]:
    full = RuleIn(rule_id=rule_id, **body.model_dump())
    _validate(full)
    ctx = require_writer(request)
    await _ensure_rule_room(request, ctx, rule_id)
    await request.app.state.app_state.alerts_repo.save_rule(
        ctx,
        RuleRow(
            rule_id=rule_id,
            expression=full.expression,
            severity=full.severity,
            cooldown_seconds=int(full.cooldown_hours * 3600),
            scope=full.scope,
        ),
    )
    return {"rule_id": rule_id, "expression": full.expression}


class EnabledIn(BaseModel):
    enabled: bool


@router.patch("/alerts/rules/{rule_id}")
async def toggle_rule(rule_id: str, body: EnabledIn, request: Request) -> dict[str, Any]:
    ctx = require_writer(request)
    found = await request.app.state.app_state.alerts_repo.set_rule_enabled(
        ctx, rule_id, body.enabled
    )
    if not found:
        raise HTTPException(status_code=404, detail="no such rule")
    return {"rule_id": rule_id, "enabled": body.enabled}


@router.delete("/alerts/rules/{rule_id}", status_code=204)
async def remove_rule(rule_id: str, request: Request) -> None:
    ctx = require_writer(request)
    if not await request.app.state.app_state.alerts_repo.delete_rule(ctx, rule_id):
        raise HTTPException(status_code=404, detail="no such rule")


@router.post("/alerts/{alert_id}/read", status_code=204)
async def mark_read(alert_id: str, request: Request) -> None:
    ctx = require_writer(request)
    if not await request.app.state.app_state.alerts_repo.acknowledge_alert(ctx, alert_id):
        raise HTTPException(
            status_code=404, detail="no such alert"
        )  # 404 also hides other tenants'


@router.get("/alerts")
async def list_alerts(request: Request, limit: int = 50) -> list[dict[str, Any]]:
    state = request.app.state.app_state
    ctx = ctx_of(request)
    rows = await state.alerts_repo.recent_alerts(ctx, max(1, min(limit, 200)))
    return [
        {
            "alert_id": r["alert_id"],
            "rule_id": r["rule_id"],
            "subject": r["subject"],
            "severity": r["severity"],
            "value": r["value"],
            "fired_at": r["fired_at"].isoformat(),
            "causes": r["causes"],
            "acknowledged": r["acknowledged"],
        }
        for r in rows
    ]
