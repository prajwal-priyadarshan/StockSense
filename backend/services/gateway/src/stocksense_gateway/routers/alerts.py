"""Alert rules and fired alerts (PHASE-06 §6.3). A rule is validated before it is stored, so a
malformed rule is rejected with a clear message instead of failing later inside the Sentinel."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from stocksense_alerts.sentinel import Rule
from stocksense_data_access.alerts_repo import RuleRow

from stocksense_gateway.auth import require_writer
from stocksense_gateway.auth import tenant_of as ctx_of

router = APIRouter()


class RuleIn(BaseModel):
    rule_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    expression: str = Field(min_length=3, max_length=120)
    severity: str = Field(default="warning", pattern="^(info|warning|critical)$")
    cooldown_hours: float = Field(default=24.0, ge=0.0, le=24.0 * 30)


@router.post("/alert-rules", status_code=201)
async def create_rule(body: RuleIn, request: Request) -> dict[str, Any]:
    try:
        Rule.parse(
            body.rule_id,
            body.expression,
            severity=body.severity,  # type: ignore[arg-type]
            cooldown=timedelta(hours=body.cooldown_hours),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    state = request.app.state.app_state
    ctx = require_writer(request)
    await state.alerts_repo.save_rule(
        ctx,
        RuleRow(
            rule_id=body.rule_id,
            expression=body.expression,
            severity=body.severity,
            cooldown_seconds=int(body.cooldown_hours * 3600),
        ),
    )
    return {"rule_id": body.rule_id, "expression": body.expression}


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
