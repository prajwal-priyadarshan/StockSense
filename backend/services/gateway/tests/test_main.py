import json
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from stocksense_data_access.forecasts_repo import ResolvedRow, StoredForecast
from stocksense_domain import Bar, MarketSessionState, Symbol
from stocksense_gateway.main import create_app
from stocksense_observability import HealthCheck
from stocksense_security import KeyRing, issue_access_token
from stocksense_tenancy import Role, TenantContext

JWT_SECRET = "test-signing-secret-0123456789-abcdefghij"
NOW = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)
TENANT = uuid.UUID("11111111-1111-1111-1111-111111111111")
USER = uuid.UUID("22222222-2222-2222-2222-222222222222")


class _FakeClock:
    def now(self) -> datetime:
        # Real time, not the fixed NOW above: /v1/auth/login mints a JWT from this, and PyJWT
        # validates `exp` against the real wall clock internally (no injectable Clock there).
        return datetime.now(UTC)

    def market_session(self, now: datetime | None = None) -> MarketSessionState:
        return MarketSessionState.NORMAL


class _FakeWatchlistRepo:
    def __init__(self) -> None:
        self._symbols: list[str] = ["INFY"]

    async def current(self, ctx: TenantContext, user_id: uuid.UUID, as_of: datetime) -> list[str]:
        return self._symbols

    async def set_watchlist(
        self, ctx: TenantContext, user_id: uuid.UUID, symbols: list[str], known_time: datetime
    ) -> None:
        self._symbols = symbols


class _FakeBarsRepo:
    async def read_bars(
        self, interval: str, symbol: Symbol, start: datetime, end: datetime
    ) -> list[Bar]:
        return [
            Bar(
                symbol=symbol,
                bar_start=NOW,
                bar_end=NOW + timedelta(minutes=1),
                open=100,
                high=101,
                low=99,
                close=100.5,
                volume=1000,
            )
        ]


class _FakeLiveState:
    def __init__(self, has_quote: bool = True) -> None:
        self._has_quote = has_quote

    async def get_quote(self, symbol: str) -> dict[str, str]:
        if not self._has_quote:
            return {}
        return {"ltp": "1500.5", "volume": "1000"}


class _FakeBeliefHotCopy:
    def __init__(self, cached: dict[tuple[str, int], dict[str, object]] | None = None) -> None:
        self._cached = cached or {}

    async def get_belief(self, symbol: str, horizon: int) -> dict[str, object] | None:
        return self._cached.get((symbol, horizon))


class _FakeRedis:
    async def hgetall(self, key: str) -> dict[str, str]:
        return {"status": "connected", "updated_at": datetime.now(UTC).isoformat()}

    async def ping(self) -> None:
        return None


class _FakeSettings:
    def __init__(self) -> None:
        self.llm_model = None
        self.gateway_login_password = _FakeSecret("test-password")
        self.gateway_jwt_secret = _FakeSecret(JWT_SECRET)


class _FakeSecret:
    def __init__(self, value: str) -> None:
        self._value = value

    def get_secret_value(self) -> str:
        return self._value


class _FakeForecastsRepo:
    def __init__(self, open_rows: list[StoredForecast], resolved: list[ResolvedRow]) -> None:
        self._open = open_rows
        self._resolved = resolved

    async def latest_for_symbol(self, symbol: str, limit: int = 20) -> list[StoredForecast]:
        return [row for row in self._open if row.symbol == symbol][:limit]

    async def resolved_rows(self) -> list[ResolvedRow]:
        return list(self._resolved)

    async def history_for_symbol(
        self, symbol: str, limit: int = 100, horizon: int | None = None
    ) -> list[dict[str, object]]:
        return [
            {
                "forecast_id": "f1", "model": "ewma_normal", "horizon": 5,
                "issue_date": date(2026, 9, 1), "maturity_date": date(2026, 9, 8),
                "issue_close": 100.0, "quantiles": {"0.5": 0.0}, "scenario_probs": {},
                "status": "resolved", "realised_return": 0.01, "realised_scenario": "range",
                "metrics": None,
            }
        ][:limit]  # fmt: skip


class _FakeBeliefsRepo:
    def __init__(self, beliefs: list[dict[str, object]], evidence: list[object]) -> None:
        self._beliefs = beliefs
        self._evidence = evidence

    async def latest_beliefs(self, symbol: str | None = None) -> list[dict[str, object]]:
        return [b for b in self._beliefs if symbol is None or b["symbol"] == symbol]

    async def recent_evidence(self, symbol: str, since: object) -> list[object]:
        return [e for e in self._evidence if getattr(e, "symbol", None) == symbol]

    async def reliability_snapshot(self) -> dict[str, object]:
        return {
            "as_of": date(2026, 11, 17),
            "sources": [{"source": "technical", "horizon": 5, "weight": 0.62, "n_resolved": 300}],
            "tempering": [{"horizon": 5, "tau": 0.04, "n_resolved": 300}],
        }

    async def evidence_by_id(self, evidence_id: str) -> object | None:
        from stocksense_data_access.belief_repo import EvidenceRow

        if evidence_id != "ev-1":
            return None
        return EvidenceRow(
            "ev-1", "INFY", "technical.breakout_20d:strong", "technical.breakout_20d", "strong",
            "technical", "c1", date(2026, 9, 1), NOW, 3.0,
        )  # fmt: skip


class _FakeConversationsRepo:
    def __init__(self) -> None:
        self.sessions: dict[uuid.UUID, list[object]] = {}

    async def create_session(self, ctx: TenantContext, user_id: uuid.UUID) -> uuid.UUID:
        sid = uuid.uuid4()
        self.sessions[sid] = []
        return sid

    async def session_exists(
        self, ctx: TenantContext, session_id: uuid.UUID, user_id: uuid.UUID
    ) -> bool:
        return session_id in self.sessions

    async def append(self, ctx: TenantContext, session_id: uuid.UUID, message: object) -> None:
        self.sessions[session_id].append(message)


class _FakeTradingRepo:
    policy: dict[str, object] | None = None

    async def get_policy(self, ctx: TenantContext) -> dict[str, object] | None:
        return self.policy

    async def save_policy(self, ctx: TenantContext, **kw: object) -> int:
        self.policy = {
            "trading_enabled": kw["trading_enabled"],
            "limits": kw["limits"],
            "disclosure_acknowledged_at": kw["acknowledged_at"],
            "version": 1,
        }
        return 1

    def __init__(self) -> None:
        self.proposals: dict[str, dict[str, object]] = {
            "awaiting": {
                "proposal_id": "awaiting",
                "symbol": "INFY",
                "side": "buy",
                "horizon": 5,
                "quantity": 10,
                "limit_price": 1500.0,
                "notional": 15000.0,
                "state": "awaiting_approval",
                "policy_version": "policy-v1",
                "rationale": {"policy": "policy-v1"},
                "risk_results": [],
                "expires_at": datetime(2026, 10, 7, 10, 0, tzinfo=UTC),
                "decided_by": None,
            },
            "done": {
                "proposal_id": "done",
                "symbol": "TCS",
                "side": "buy",
                "horizon": 5,
                "quantity": 1,
                "limit_price": 3000.0,
                "notional": 3000.0,
                "state": "expired",
                "policy_version": "policy-v1",
                "rationale": {},
                "risk_results": [],
                "expires_at": datetime(2026, 10, 7, 10, 0, tzinfo=UTC),
                "decided_by": None,
            },
        }

    async def get_proposal(self, ctx: TenantContext, proposal_id: str) -> dict[str, object] | None:
        return self.proposals.get(proposal_id)

    async def list_proposals(
        self, ctx: TenantContext, state: str | None = None, limit: int = 50
    ) -> list[dict[str, object]]:
        return [p for p in self.proposals.values() if state is None or p["state"] == state]

    async def list_orders(self, ctx: TenantContext, limit: int = 50) -> list[dict[str, object]]:
        return []

    async def get_order(self, ctx: TenantContext, client_order_id: str) -> dict[str, object] | None:
        return None

    async def transitions_of(
        self, ctx: TenantContext, client_order_id: str
    ) -> list[dict[str, object]]:
        return []

    async def positions(self, ctx: TenantContext) -> list[dict[str, object]]:
        return [{"symbol": "INFY", "quantity": 10, "average_cost": 1000.0, "realised_pnl": 50.0}]

    async def market_snapshot(self, symbol: str) -> object:
        from types import SimpleNamespace

        return SimpleNamespace(last_close=1100.0)

    async def killswitch(self, ctx: TenantContext) -> dict[str, object]:
        return {"active": False, "reason": "", "changed_by": "", "changed_known_time": None}


class _FakeAlertsRepo:
    def __init__(self) -> None:
        self.rules: list[object] = []
        self.alerts: list[dict[str, object]] = []
        self.seen: list[TenantContext] = []

    async def save_rule(self, ctx: TenantContext, rule: object) -> None:
        self.rules.append(rule)

    async def recent_alerts(self, ctx: TenantContext, limit: int = 50) -> list[dict[str, object]]:
        self.seen.append(ctx)
        return self.alerts[:limit]

    async def list_rules(self, ctx: TenantContext) -> list[dict[str, object]]:
        return [
            {
                "rule_id": r.rule_id,  # type: ignore[attr-defined]
                "expression": r.expression,  # type: ignore[attr-defined]
                "severity": r.severity,  # type: ignore[attr-defined]
                "cooldown_seconds": r.cooldown_seconds,  # type: ignore[attr-defined]
                "enabled": True,
                "scope": getattr(r, "scope", "universe"),
            }
            for r in self.rules
        ]

    async def set_rule_enabled(self, ctx: TenantContext, rule_id: str, enabled: bool) -> bool:
        return any(r.rule_id == rule_id for r in self.rules)  # type: ignore[attr-defined]

    async def delete_rule(self, ctx: TenantContext, rule_id: str) -> bool:
        before = len(self.rules)
        self.rules = [r for r in self.rules if r.rule_id != rule_id]  # type: ignore[attr-defined]
        return len(self.rules) < before

    async def acknowledge_alert(self, ctx: TenantContext, alert_id: str) -> bool:
        return alert_id == "known"


class _FakeAnalysisRepo:
    def __init__(self, completed: list[dict[str, object]]) -> None:
        self._completed = {str(r["workflow_id"]): r for r in completed}

    async def get(self, ctx: TenantContext, workflow_id: str) -> dict[str, object] | None:
        return self._completed.get(workflow_id)


class _FakeAppState:
    def __init__(
        self,
        *,
        has_quote: bool = True,
        ready: bool = True,
        open_forecasts: list[StoredForecast] | None = None,
        resolved: list[ResolvedRow] | None = None,
        beliefs: list[dict[str, object]] | None = None,
        evidence: list[object] | None = None,
        dashboard_beliefs: dict[tuple[str, int], dict[str, object]] | None = None,
    ) -> None:
        self.clock = _FakeClock()
        self.settings = _FakeSettings()
        self.watchlist_repo = _FakeWatchlistRepo()
        self.bars_repo = _FakeBarsRepo()
        self.forecasts_repo = _FakeForecastsRepo(open_forecasts or [], resolved or [])
        self.beliefs_repo = _FakeBeliefsRepo(beliefs or [], evidence or [])
        self.conversations_repo = _FakeConversationsRepo()
        self.llm = None
        self.known = {"INFY", "TCS"}
        self.alerts_repo = _FakeAlertsRepo()
        self.trading_repo = _FakeTradingRepo()
        self.operator = "operator"
        self.signals: list[tuple[str, str, str]] = []
        self.killswitch_on = False
        self.analysis_repo = _FakeAnalysisRepo(completed=[])
        self.started: list[tuple[str, int]] = []
        self.analysis_statuses: dict[str, str] = {}
        self.analysis_progress_by_id: dict[str, list[str]] = {}
        self.refresh_calls = 0
        self.live_state = _FakeLiveState(has_quote=has_quote)
        self.belief_hot_copy = _FakeBeliefHotCopy(dashboard_beliefs)
        self.redis = _FakeRedis()
        self.owner_ctx = TenantContext(tenant_id=TENANT, user_id=USER, role=Role.OWNER)
        self._ready = ready

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def known_symbols(self) -> set[str]:
        return set(self.known)

    async def signal_proposal(self, proposal_id: str, decision: str, by: str) -> None:
        self.signals.append((proposal_id, decision, by))

    def reauthenticate(self, password: str) -> bool:
        return password == "test-password"

    async def set_killswitch(
        self, ctx: TenantContext, *, active: bool, reason: str, by: str
    ) -> list[str]:
        self.killswitch_on = active
        return ["so-cancelled"] if active else []

    async def start_analysis(
        self, ctx: TenantContext, symbol: str, horizon: int, snapshot: date
    ) -> str:
        self.started.append((symbol, horizon))
        return f"deep-{ctx.tenant_id}-{symbol}-h{horizon}-{snapshot.isoformat()}"

    async def analysis_status(self, workflow_id: str) -> str | None:
        return self.analysis_statuses.get(workflow_id)

    async def analysis_progress(self, workflow_id: str) -> list[str] | None:
        return self.analysis_progress_by_id.get(workflow_id)

    async def refresh_stale_belief(self) -> str:
        self.refresh_calls += 1
        return "eod-2026-10-13"

    async def readiness_checks(self) -> dict[str, HealthCheck]:
        async def ok() -> None:
            return None

        async def failing() -> None:
            raise RuntimeError("db down")

        return {"postgres": ok if self._ready else failing}


def _auth_headers(tenant: uuid.UUID = TENANT, role: str = "owner") -> dict[str, str]:
    # The fake clock reports real time (see _FakeClock), so tokens are minted against it.
    token = issue_access_token(
        KeyRing.from_secrets(JWT_SECRET),
        user_id=USER,
        tenant_id=tenant,
        role=role,
        now=datetime.now(UTC),
    )
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid.uuid4())}


def test_healthz_and_metrics_need_no_auth() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/metrics").status_code == 200


def test_readyz_reflects_readiness() -> None:
    app = create_app(_FakeAppState(ready=False), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        assert client.get("/readyz").status_code == 503


def test_v1_routes_require_auth() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        assert client.get("/v1/dashboard").status_code == 401
        assert client.get("/v1/stocks/INFY").status_code == 401
        assert client.get("/v1/watchlist").status_code == 401
        assert client.get("/v1/system/status").status_code == 401


def test_dashboard_returns_quotes_for_watchlist_symbols() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get("/v1/dashboard", headers=_auth_headers())
        assert response.status_code == 200
        body = response.json()
        assert body["quotes"][0]["symbol"] == "INFY"
        assert body["market_status"] == "normal"


def test_dashboard_quote_carries_a_belief_panel_from_the_hot_copy() -> None:
    """PHASE-04 §16 (2026-10-13): the dashboard belief panel reads the Redis hot copy, not the
    ledger, so it is present on every quote the watchlist already fetched."""
    cached = {
        ("INFY", 5): {
            "probabilities": {"rerate": 0.6, "range": 0.3, "derate": 0.1},
            "no_edge": False,
        }
    }
    app = create_app(_FakeAppState(dashboard_beliefs=cached), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        body = client.get("/v1/dashboard", headers=_auth_headers()).json()
    belief = body["quotes"][0]["belief"]
    assert belief == {"horizon": 5, "rerate": 0.6, "range": 0.3, "derate": 0.1, "no_edge": False}


def test_dashboard_quote_belief_is_none_without_a_cached_belief() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        body = client.get("/v1/dashboard", headers=_auth_headers()).json()
    assert body["quotes"][0]["belief"] is None


def test_stock_page_returns_quote_and_bars() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get("/v1/stocks/infy", headers=_auth_headers())
        assert response.status_code == 200
        body = response.json()
        assert body["symbol"] == "INFY"
        assert len(body["bars_1m"]) == 1


def test_stock_page_404_when_no_live_quote() -> None:
    app = create_app(_FakeAppState(has_quote=False), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get("/v1/stocks/INFY", headers=_auth_headers())
        assert response.status_code == 404


def test_login_with_correct_password_returns_a_usable_token() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        login_response = client.post("/v1/auth/login", json={"password": "test-password"})
        assert login_response.status_code == 200
        token = login_response.json()["token"]

        dashboard_response = client.get(
            "/v1/dashboard", headers={"Authorization": f"Bearer {token}"}
        )
        assert dashboard_response.status_code == 200


def test_login_with_wrong_password_is_rejected() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.post("/v1/auth/login", json={"password": "wrong"})
        assert response.status_code == 401


def test_get_and_put_watchlist() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        get_response = client.get("/v1/watchlist", headers=_auth_headers())
        assert get_response.json()["symbols"] == ["INFY"]

        put_response = client.put(
            "/v1/watchlist", json={"symbols": ["TCS"]}, headers=_auth_headers()
        )
        assert put_response.status_code == 200
        assert put_response.json()["symbols"] == ["TCS"]


def test_system_status() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get("/v1/system/status", headers=_auth_headers())
        assert response.status_code == 200
        body = response.json()
        assert body["feed_status"] == "connected"
        assert body["market_session"] == "normal"


def _stored_forecast(**overrides: object) -> StoredForecast:
    values: dict[str, object] = {
        "forecast_id": "f1",
        "symbol": "INFY",
        "model": "ewma_normal",
        "horizon": 1,
        "issue_date": date(2026, 10, 5),
        "maturity_date": date(2026, 10, 6),
        "issue_close": 100.0,
        "quantiles": {"0.1": -0.1, "0.5": 0.0, "0.9": 0.1},
        "baseline_quantiles": {"0.1": -0.1, "0.5": 0.0, "0.9": 0.1},
        "scenario_probs": {"rerate": 0.2, "range": 0.6, "derate": 0.2},
        "sigma_h": 0.06,
    }
    values.update(overrides)
    return StoredForecast(**values)  # type: ignore[arg-type]


def test_stock_page_converts_forecast_log_returns_into_price_bands() -> None:
    forecast = _stored_forecast()
    app = create_app(_FakeAppState(open_forecasts=[forecast]), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get("/v1/stocks/INFY", headers=_auth_headers())
    body = response.json()
    assert len(body["forecasts"]) == 1
    bands = body["forecasts"][0]["price_quantiles"]
    assert bands["0.5"] == 100.0
    assert bands["0.9"] == 110.52  # 100 * exp(0.1), rounded to paise
    assert bands["0.1"] == 90.48
    assert body["forecasts"][0]["scenario_probs"]["range"] == 0.6


def test_calibration_reports_rolling_and_all_history_windows() -> None:
    resolved = [
        ResolvedRow(
            forecast_id=f"f{i}",
            symbol="INFY",
            model="ewma_normal",
            horizon=1,
            origin="live",
            maturity_date=date(2026, 1, 1) + timedelta(days=i),
            covered_50=True,
            covered_80=i % 5 != 0,  # 80% coverage
            covered_90=True,
            crps=0.01,
            brier=0.4,
            width_80=0.03,
        )
        for i in range(10)
    ]
    app = create_app(_FakeAppState(resolved=resolved), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get("/v1/calibration", headers=_auth_headers())
    body = response.json()
    assert response.status_code == 200
    assert body["resolved_forecasts"] == 10
    all_history = [w for w in body["windows"] if w["window"] >= 10**9]
    assert len(all_history) == 1
    assert all_history[0]["n"] == 10
    assert all_history[0]["coverage_80"] == 0.8


def test_calibration_is_empty_before_any_forecast_resolves() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        body = client.get("/v1/calibration", headers=_auth_headers()).json()
    assert body == {"resolved_forecasts": 0, "windows": []}


def test_calibration_publishes_all_history_gauges_for_grafana() -> None:
    """PHASE-03 §16 (2026-10-13): the Grafana calibration dashboard reads these gauges, not the
    JSON response, so a request must leave them set to the all-history numbers."""
    from stocksense_gateway.routers.calibration import coverage_80_ratio, mean_crps

    resolved = [
        ResolvedRow(
            forecast_id="f0",
            symbol="INFY",
            model="ewma_normal",
            horizon=1,
            origin="live",
            maturity_date=date(2026, 1, 1),
            covered_50=True,
            covered_80=True,
            covered_90=True,
            crps=0.02,
            brier=0.4,
            width_80=0.03,
        )
    ]
    app = create_app(_FakeAppState(resolved=resolved), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        client.get("/v1/calibration", headers=_auth_headers())
    assert coverage_80_ratio.labels(model="ewma_normal", horizon="1")._value.get() == 1.0
    assert mean_crps.labels(model="ewma_normal", horizon="1")._value.get() == 0.02


def _belief(
    symbol: str,
    horizon: int,
    rerate: float,
    derate: float,
    no_edge: bool = False,
    issue_date: date | None = None,
) -> dict[str, object]:
    return {
        "symbol": symbol,
        "horizon": horizon,
        # Fresh by default (today, per the fake clock's real wall-clock "now") so no existing
        # test accidentally trips the chat staleness/fast-refresh hook below. Pass issue_date
        # explicitly to test that hook.
        "issue_date": issue_date or datetime.now(UTC).date(),
        "probabilities": {"rerate": rerate, "range": 1 - rerate - derate, "derate": derate},
        "total_weight": 1.5,
        "top_keys": [["technical.breakout_20d:strong", 0.9]],
        "no_edge": no_edge,
        "no_edge_reasons": ["no scenario above 45% (leader 40%)"] if no_edge else [],
        "challenges": [{"check": "thin_sample", "action": "downweight"}],
    }


def test_stock_page_includes_the_belief_with_its_top_evidence() -> None:
    app = create_app(_FakeAppState(beliefs=[_belief("INFY", 5, 0.6, 0.1)]), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        body = client.get("/v1/stocks/INFY", headers=_auth_headers()).json()
    assert body["beliefs"][0]["horizon"] == 5
    assert body["beliefs"][0]["probabilities"]["rerate"] == 0.6
    assert body["beliefs"][0]["top_evidence"] == [["technical.breakout_20d:strong", 0.9]]
    assert body["beliefs"][0]["challenges"] == ["thin_sample (downweight)"]


def test_screener_ranks_by_rerate_minus_derate_and_excludes_no_edge_from_lists() -> None:
    beliefs = [
        _belief("AAA", 5, 0.7, 0.1),  # score 0.6
        _belief("BBB", 5, 0.2, 0.6),  # score -0.4
        _belief("CCC", 5, 0.8, 0.05, no_edge=True),  # strongest, but no edge
        _belief("DDD", 1, 0.9, 0.05),  # other horizon, ignored
    ]
    app = create_app(_FakeAppState(beliefs=beliefs), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        body = client.get("/v1/screener?horizon=5", headers=_auth_headers()).json()
    assert [item["symbol"] for item in body["rerate"]] == ["AAA"]
    assert [item["symbol"] for item in body["derate"]] == ["BBB"]
    assert body["no_edge"] == 1
    assert any("driven by" in reason for reason in body["rerate"][0]["reasons"])


def test_screener_rejects_an_out_of_range_horizon() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get("/v1/screener?horizon=0", headers=_auth_headers())
    assert response.status_code == 422


def _sse_events(text: str) -> list[tuple[str, dict[str, object]]]:
    import json as _json

    events: list[tuple[str, dict[str, object]]] = []
    for block in text.strip().split("\n\n"):
        name = block.split("\n")[0].removeprefix("event: ")
        data = block.split("\n")[1].removeprefix("data: ")
        events.append((name, _json.loads(data)))
    return events


def _new_session(client: TestClient) -> str:
    response = client.post("/v1/chat/sessions", headers=_auth_headers())
    assert response.status_code == 201
    return str(response.json()["session_id"])


def test_a_belief_question_streams_route_tokens_and_done() -> None:
    app = create_app(_FakeAppState(beliefs=[_belief("INFY", 5, 0.61, 0.12)]), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        sid = _new_session(client)
        response = client.post(
            f"/v1/chat/sessions/{sid}/messages",
            json={"content": "what is the belief for INFY over 5 sessions"},
            headers=_auth_headers(),
        )
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _sse_events(response.text)
    assert events[0] == ("route", {"intent": "belief", "symbol": "INFY", "horizon": 5})
    assert events[-1][0] == "done"
    assert events[-1][1]["source"] == "template"
    assert events[-1][1]["reasons"] == ["no model configured"]
    streamed = "".join(str(data["text"]) for name, data in events if name == "token")
    assert "re-rating probability 61%" in streamed


def test_a_stale_belief_states_its_age_and_triggers_a_refresh() -> None:
    old = _belief("INFY", 5, 0.61, 0.12, issue_date=date(2026, 9, 1))
    fake = _FakeAppState(beliefs=[old])
    app = create_app(fake, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        sid = _new_session(client)
        response = client.post(
            f"/v1/chat/sessions/{sid}/messages",
            json={"content": "what is the belief for INFY over 5 sessions"},
            headers=_auth_headers(),
        )
    done = _sse_events(response.text)[-1][1]
    assert fake.refresh_calls == 1
    assert any("days old" in r and "eod-2026-10-13" in r for r in done["reasons"])


def test_a_fresh_belief_does_not_trigger_a_refresh() -> None:
    fake = _FakeAppState(beliefs=[_belief("INFY", 5, 0.61, 0.12)])
    app = create_app(fake, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        sid = _new_session(client)
        client.post(
            f"/v1/chat/sessions/{sid}/messages",
            json={"content": "what is the belief for INFY over 5 sessions"},
            headers=_auth_headers(),
        )
    assert fake.refresh_calls == 0


def test_streamed_tokens_reassemble_into_the_stored_answer() -> None:
    fake = _FakeAppState(beliefs=[_belief("INFY", 5, 0.61, 0.12)])
    app = create_app(fake, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        sid = _new_session(client)
        response = client.post(
            f"/v1/chat/sessions/{sid}/messages",
            json={"content": "INFY belief"},
            headers=_auth_headers(),
        )
    streamed = "".join(str(d["text"]) for n, d in _sse_events(response.text) if n == "token")
    stored = fake.conversations_repo.sessions[uuid.UUID(sid)][-1]
    assert streamed.strip() == stored.content  # type: ignore[attr-defined]


def test_an_ambiguous_message_gets_a_clarifying_question_and_no_facts() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        sid = _new_session(client)
        response = client.post(
            f"/v1/chat/sessions/{sid}/messages",
            json={"content": "tell me about the stock"},
            headers=_auth_headers(),
        )
    events = _sse_events(response.text)
    done = events[-1][1]
    assert done["source"] == "clarify"
    assert done["facts"] == []
    # No intent in the message, so the answer lists what can be shown instead of guessing.
    assert "Which would you like?" in "".join(str(d["text"]) for n, d in events if n == "token")


def test_a_question_with_no_stored_belief_says_so_rather_than_inventing_one() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        sid = _new_session(client)
        response = client.post(
            f"/v1/chat/sessions/{sid}/messages",
            json={"content": "INFY belief over 20 sessions"},
            headers=_auth_headers(),
        )
    done = _sse_events(response.text)[-1][1]
    assert done["source"] == "unavailable"


def test_an_unknown_session_is_not_found() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.post(
            f"/v1/chat/sessions/{uuid.uuid4()}/messages",
            json={"content": "INFY belief"},
            headers=_auth_headers(),
        )
    assert response.status_code == 404


def test_an_empty_message_is_rejected_by_validation() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        sid = _new_session(client)
        response = client.post(
            f"/v1/chat/sessions/{sid}/messages", json={"content": ""}, headers=_auth_headers()
        )
    assert response.status_code == 422


def test_a_malformed_alert_rule_is_rejected_before_it_is_stored() -> None:
    state = _FakeAppState()
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.post(
            "/v1/alert-rules",
            json={"rule_id": "derate", "expression": "derate is high"},
            headers=_auth_headers(),
        )
    assert response.status_code == 422
    assert state.alerts_repo.rules == []


def test_a_valid_alert_rule_is_stored_with_its_cooldown_in_seconds() -> None:
    state = _FakeAppState()
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.post(
            "/v1/alert-rules",
            json={
                "rule_id": "derate-40",
                "expression": "belief.derate.5 > 0.40",
                "severity": "critical",
                "cooldown_hours": 2,
            },
            headers=_auth_headers(),
        )
    assert response.status_code == 201
    stored = state.alerts_repo.rules[0]
    assert stored.cooldown_seconds == 7200  # type: ignore[attr-defined]
    assert stored.severity == "critical"  # type: ignore[attr-defined]


def test_starting_an_analysis_returns_a_workflow_id_and_rejects_other_horizons() -> None:
    state = _FakeAppState()
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        ok = client.post("/v1/analysis?symbol=infy&horizon=5", headers=_auth_headers())
        bad = client.post("/v1/analysis?symbol=infy&horizon=7", headers=_auth_headers())
    assert ok.status_code == 202 and ok.json()["workflow_id"].startswith(f"deep-{TENANT}-INFY-h5-")
    assert bad.status_code == 422
    assert state.started == [("INFY", 5)]


def test_a_completed_analysis_returns_its_stored_report() -> None:
    from datetime import date as _date

    report = {
        "workflow_id": f"deep-{TENANT}-INFY-h5-2026-10-06",
        "symbol": "INFY",
        "horizon": 5,
        "snapshot_date": _date(2026, 10, 6),
        "stages": ["gathering", "narrating", "saving", "done"],
        "narrative": "INFY over 5 sessions: re-rating probability 61%. [F1]",
        "answer_source": "template",
        "reasons": ["no model configured"],
        "facts": ["INFY over 5 sessions: re-rating probability 61%."],
    }
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    app.state.app_state.analysis_repo = _FakeAnalysisRepo([report])
    with TestClient(app) as client:
        body = client.get(
            f"/v1/analysis/deep-{TENANT}-INFY-h5-2026-10-06", headers=_auth_headers()
        ).json()
    assert body["status"] == "completed" and body["stages"][-1] == "done"


def _parse_sse(raw: str) -> list[tuple[str, dict[str, object]]]:
    events = []
    for block in raw.strip().split("\n\n"):
        lines = block.split("\n")
        name = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        events.append((name, data))
    return events


def test_analysis_stream_emits_a_stage_event_per_new_stage_then_done(monkeypatch) -> None:
    import stocksense_gateway.routers.analysis as analysis_module

    monkeypatch.setattr(analysis_module, "PROGRESS_POLL_SECONDS", 0)
    state = _FakeAppState()
    workflow_id = f"deep-{TENANT}-INFY-h5-2026-10-06"
    progress_calls = [["gathering"], ["gathering", "narrating", "saving", "done"]]
    report = {
        "workflow_id": workflow_id,
        "narrative": "done narrative",
        "answer_source": "template",
        "stages": ["gathering", "narrating", "saving", "done"],
    }

    async def fake_progress(wf_id: str) -> list[str] | None:
        return progress_calls.pop(0) if progress_calls else None

    async def fake_get(ctx: object, wf_id: str) -> dict[str, object] | None:
        return report if not progress_calls else None

    state.analysis_progress = fake_progress  # type: ignore[method-assign]
    state.analysis_repo.get = fake_get  # type: ignore[method-assign]
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get(f"/v1/analysis/{workflow_id}/stream", headers=_auth_headers())
    events = _parse_sse(response.text)
    stage_events = [e for e in events if e[0] == "stage"]
    assert [e[1]["stage"] for e in stage_events] == ["gathering", "narrating", "saving", "done"]
    assert events[-1][0] == "done"
    assert events[-1][1]["narrative"] == "done narrative"


def test_analysis_stream_emits_an_error_event_for_an_unknown_workflow() -> None:
    state = _FakeAppState()
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get(f"/v1/analysis/deep-{TENANT}-nope/stream", headers=_auth_headers())
    events = _parse_sse(response.text)
    assert events == [("error", {"detail": "unknown analysis"})]


def test_an_unknown_analysis_is_not_found_and_a_running_one_reports_its_status() -> None:
    state = _FakeAppState()
    state.analysis_statuses[f"deep-{TENANT}-TCS-h1-x"] = "running"
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        running = client.get(f"/v1/analysis/deep-{TENANT}-TCS-h1-x", headers=_auth_headers())
        missing = client.get("/v1/analysis/nope", headers=_auth_headers())
    assert running.json() == {"workflow_id": f"deep-{TENANT}-TCS-h1-x", "status": "running"}
    assert missing.status_code == 404


def test_approving_a_proposal_that_is_awaiting_sends_the_signal() -> None:
    # A fresh, supporting belief is required: proposal_sanity (PHASE-07 §15) re-checks the
    # current belief at approval time, not just whatever justified the proposal originally.
    state = _FakeAppState(beliefs=[_belief("INFY", 5, 0.61, 0.1)])
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.post("/v1/proposals/awaiting/approve", headers=_auth_headers())
    assert response.status_code == 202
    assert state.signals == [("awaiting", "approve", str(USER))]


def test_a_proposal_that_is_not_awaiting_cannot_be_approved() -> None:
    state = _FakeAppState(beliefs=[_belief("INFY", 5, 0.61, 0.1)])
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.post("/v1/proposals/done/approve", headers=_auth_headers())
    assert response.status_code == 409
    assert state.signals == []


def test_proposal_sanity_blocks_approval_when_no_current_belief_supports_it() -> None:
    """PHASE-07 §15 handoff: the Skeptic's proposal_sanity check, implemented fully. No belief at
    all for the proposal's (symbol, horizon) any more is one of the things it blocks on."""
    state = _FakeAppState()  # no beliefs configured
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.post("/v1/proposals/awaiting/approve", headers=_auth_headers())
    assert response.status_code == 409
    assert "proposal_sanity_no_current_belief" in response.json()["detail"]
    assert state.signals == []  # the workflow is never signalled


def test_proposal_sanity_still_shows_on_a_listed_proposal_without_blocking_the_list() -> None:
    state = _FakeAppState()  # no beliefs configured -> the "awaiting" proposal is unsupported
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        body = client.get("/v1/proposals", headers=_auth_headers()).json()
    awaiting = next(p for p in body if p["proposal_id"] == "awaiting")
    checks = [c["check"] for c in awaiting["proposal_sanity"]]
    assert "proposal_sanity_no_current_belief" in checks


def test_rejecting_a_proposal_is_never_blocked_by_proposal_sanity() -> None:
    state = _FakeAppState()  # no beliefs configured
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.post("/v1/proposals/awaiting/reject", headers=_auth_headers())
    assert response.status_code == 202
    assert state.signals == [("awaiting", "reject", str(USER))]


def test_the_kill_switch_needs_the_password_again() -> None:
    state = _FakeAppState()
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        wrong = client.post(
            "/v1/killswitch",
            json={"active": True, "reason": "test stop", "password": "nope"},
            headers=_auth_headers(),
        )
        assert wrong.status_code == 403
        assert not state.killswitch_on  # a failed re-authentication changes nothing
        right = client.post(
            "/v1/killswitch",
            json={"active": True, "reason": "test stop", "password": "test-password"},
            headers=_auth_headers(),
        )
    assert right.status_code == 200 and right.json()["cancelled_orders"] == ["so-cancelled"]
    assert state.killswitch_on


def test_the_portfolio_values_positions_at_the_latest_close() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        body = client.get("/v1/portfolio", headers=_auth_headers()).json()
    assert body["realised_pnl"] == 50.0
    assert body["unrealised_pnl"] == 1000.0  # 10 shares, 100 above the 1000 average cost
    assert body["positions"][0]["mark"] == 1100.0


def test_an_unknown_proposal_is_not_found() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get("/v1/proposals/nope", headers=_auth_headers())
    assert response.status_code == 404


def test_another_tenants_analysis_is_indistinguishable_from_an_unknown_one() -> None:
    state = _FakeAppState()
    other = uuid.UUID("99999999-9999-9999-9999-999999999999")
    foreign_id = f"deep-{other}-INFY-h5-2026-10-06"
    state.analysis_statuses[foreign_id] = "running"  # exists in Temporal, but not ours
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        status = client.get(f"/v1/analysis/{foreign_id}", headers=_auth_headers())
        stream = client.get(f"/v1/analysis/{foreign_id}/stream", headers=_auth_headers())
    assert status.status_code == 404
    assert _parse_sse(stream.text) == [("error", {"detail": "unknown analysis"})]


def test_each_request_acts_for_the_tenant_in_its_token_not_a_fixed_owner() -> None:
    state = _FakeAppState()
    other = uuid.UUID("99999999-9999-9999-9999-999999999999")
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        assert client.get("/v1/alerts", headers=_auth_headers()).status_code == 200
        assert (
            client.get("/v1/alerts", headers=_auth_headers(tenant=other, role="viewer")).status_code
            == 200
        )
    assert [c.tenant_id for c in state.alerts_repo.seen] == [TENANT, other]
    assert state.alerts_repo.seen[1].role.value == "viewer"


def test_a_tenant_header_or_query_cannot_override_the_token() -> None:
    state = _FakeAppState()
    other = uuid.UUID("99999999-9999-9999-9999-999999999999")
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        headers = {**_auth_headers(), "X-Tenant-Id": str(other)}
        client.get(f"/v1/alerts?tenant_id={other}", headers=headers)
    assert [c.tenant_id for c in state.alerts_repo.seen] == [TENANT]


def test_a_token_with_an_unknown_role_is_rejected() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.get("/v1/alerts", headers=_auth_headers(role="superuser"))
    assert response.status_code == 401


def test_login_issues_a_token_for_the_owner_tenant() -> None:
    from stocksense_security import verify_access_token

    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        token = client.post("/v1/auth/login", json={"password": "test-password"}).json()["token"]
    claims = verify_access_token(KeyRing.from_secrets(JWT_SECRET), token, now=datetime.now(UTC))
    assert (claims.tid, claims.sub, claims.role) == (TENANT, USER, "owner")


def test_a_viewer_can_read_but_cannot_change_or_trade() -> None:
    state = _FakeAppState()
    app = create_app(state, jwt_secret=JWT_SECRET)
    viewer = _auth_headers(role="viewer")
    with TestClient(app) as client:
        assert client.get("/v1/alerts", headers=viewer).status_code == 200
        assert client.get("/v1/dashboard", headers=viewer).status_code == 200
        assert (
            client.put("/v1/watchlist", json={"symbols": ["TCS"]}, headers=viewer).status_code
            == 403
        )
        assert client.post("/v1/chat/sessions", headers=viewer).status_code == 403
        assert client.post("/v1/analysis?symbol=INFY", headers=viewer).status_code == 403
        assert client.post("/v1/proposals/awaiting/approve", headers=viewer).status_code == 403
        kill = client.post(
            "/v1/killswitch",
            json={"active": True, "reason": "test stop", "password": "test-password"},
            headers=viewer,
        )
        assert kill.status_code == 403
    assert state.signals == [] and state.killswitch_on is False


def test_a_member_can_write_but_cannot_approve_trades_or_use_the_kill_switch() -> None:
    state = _FakeAppState()
    app = create_app(state, jwt_secret=JWT_SECRET)
    member = _auth_headers(role="member")
    with TestClient(app) as client:
        assert (
            client.put("/v1/watchlist", json={"symbols": ["TCS"]}, headers=member).status_code
            == 200
        )
        assert client.post("/v1/proposals/awaiting/approve", headers=member).status_code == 403
        kill = client.post(
            "/v1/killswitch",
            json={"active": True, "reason": "test stop", "password": "test-password"},
            headers=member,
        )
        assert kill.status_code == 403
    assert state.signals == [] and state.killswitch_on is False


def test_a_trader_can_approve_and_the_decision_names_them() -> None:
    state = _FakeAppState(beliefs=[_belief("INFY", 5, 0.61, 0.1)])
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        response = client.post(
            "/v1/proposals/awaiting/approve", headers=_auth_headers(role="trader")
        )
    assert response.status_code == 202
    assert state.signals == [("awaiting", "approve", str(USER))]


def test_ranked_lists_come_from_redis_and_narrow_to_the_watchlist() -> None:
    state = _FakeAppState()

    async def zrange(
        key: str, start: int, stop: int, *, desc: bool = False
    ) -> list[tuple[str, float]]:
        assert key == "screener:strongest_calibrated_setups:5"
        return [("TCS", 0.9), ("INFY", 0.5)]

    async def hmget(key: str, fields: list[str]) -> list[str | None]:
        known = {"TCS": '{"score": 0.9, "reasons": ["re-rating lead of 0.90"]}'}
        return [known.get(field) for field in fields]

    state.redis.zrange_with_scores = zrange  # type: ignore[attr-defined]
    state.redis.hmget = hmget  # type: ignore[attr-defined]
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        url = "/v1/screener/lists/strongest_calibrated_setups"
        everyone = client.get(url, headers=_auth_headers()).json()
        assert [i["symbol"] for i in everyone["items"]] == ["TCS", "INFY"]
        assert everyone["items"][0]["reasons"] == ["re-rating lead of 0.90"]
        mine = client.get(url + "?scope=watchlist", headers=_auth_headers()).json()
        assert [i["symbol"] for i in mine["items"]] == ["INFY"]  # the fake watchlist holds INFY
        assert client.get("/v1/screener/lists/nonsense", headers=_auth_headers()).status_code == 404


def test_alert_rules_can_be_listed_updated_toggled_deleted_and_alerts_marked_read() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        body = {"expression": "belief.derate.5 > 0.40", "severity": "warning", "cooldown_hours": 6}
        put = client.put("/v1/alerts/rules/derate-watch", json=body, headers=_auth_headers())
        assert put.status_code == 200
        rules = client.get("/v1/alerts/rules", headers=_auth_headers()).json()
        assert rules[0]["rule_id"] == "derate-watch" and rules[0]["cooldown_hours"] == 6
        bad = client.put(
            "/v1/alerts/rules/x-rule", json={"expression": "nonsense"}, headers=_auth_headers()
        )
        assert bad.status_code == 422
        toggled = client.patch(
            "/v1/alerts/rules/derate-watch", json={"enabled": False}, headers=_auth_headers()
        )
        assert toggled.status_code == 200
        assert (
            client.patch(
                "/v1/alerts/rules/missing", json={"enabled": True}, headers=_auth_headers()
            ).status_code
            == 404
        )
        assert (
            client.delete("/v1/alerts/rules/derate-watch", headers=_auth_headers()).status_code
            == 204
        )
        assert (
            client.delete("/v1/alerts/rules/derate-watch", headers=_auth_headers()).status_code
            == 404
        )
        assert client.post("/v1/alerts/known/read", headers=_auth_headers()).status_code == 204
        assert client.post("/v1/alerts/nope/read", headers=_auth_headers()).status_code == 404
        viewer = _auth_headers(role="viewer")
        assert client.put("/v1/alerts/rules/r1", json=body, headers=viewer).status_code == 403


def test_evidence_by_id_and_forecast_history() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        found = client.get("/v1/evidence/ev-1", headers=_auth_headers())
        assert found.status_code == 200 and found.json()["evidence_key"].endswith(":strong")
        assert client.get("/v1/evidence/other", headers=_auth_headers()).status_code == 404
        history = client.get("/v1/stocks/infy/forecasts", headers=_auth_headers()).json()
        assert history[0]["status"] == "resolved" and history[0]["realised_scenario"] == "range"


def test_the_evidence_list_says_when_each_item_became_known() -> None:
    # The intraday producer repeats one claim many times in a session with the same date and
    # cluster; the time is what tells those rows apart.
    from stocksense_data_access.belief_repo import EvidenceRow

    rows = [
        EvidenceRow(
            f"ev-{n}", "INFY", "technical.intraday_range_expansion:weak",
            "technical.intraday_range_expansion", "weak", "technical",
            "2026-11-17|intraday_price_action", date(2026, 11, 17), NOW, 0.5,
        )
        for n in range(2)
    ]  # fmt: skip
    app = create_app(_FakeAppState(evidence=rows), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        body = client.get("/v1/stocks/INFY/evidence", headers=_auth_headers()).json()
    assert [item["known_time"] for item in body] == [NOW.isoformat().replace("+00:00", "Z")] * 2


def test_trade_decisions_are_audited_and_a_failed_audit_blocks_the_approval() -> None:
    calls: list[tuple[str, str]] = []

    class Tenant:
        fail = False

        async def record_action(self, ctx: TenantContext, action: str, **kw: object) -> None:
            if Tenant.fail:
                raise RuntimeError("audit store down")
            calls.append((action, str(kw["target"])))

    state = _FakeAppState(beliefs=[_belief("INFY", 5, 0.61, 0.1)])
    state.tenant_service = Tenant()  # type: ignore[attr-defined]
    app = create_app(state, jwt_secret=JWT_SECRET)
    trader = _auth_headers(role="trader")
    with TestClient(app) as client:
        ok = client.post("/v1/proposals/awaiting/approve", headers=trader)
        assert ok.status_code == 202
        assert calls == [("proposal.approve", "awaiting")]
        assert state.signals == [("awaiting", "approve", str(USER))]

        Tenant.fail = True
        blocked = client.post(
            "/v1/proposals/awaiting/approve", headers=_auth_headers(role="trader")
        )
        assert blocked.status_code == 503
        assert len(state.signals) == 1  # nothing was done without a record


def test_trading_policy_needs_the_disclosure_an_owner_and_limits_within_the_platform_maximum() -> (
    None
):
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        off = client.get("/v1/tenant/trading", headers=_auth_headers()).json()
        assert off["trading_enabled"] is False and off["version"] == 0  # no row: off

        no_ack = client.put(
            "/v1/tenant/trading", json={"trading_enabled": True}, headers=_auth_headers()
        )
        assert no_ack.status_code == 422 and "disclosure" in no_ack.json()["detail"]
        too_high = client.put(
            "/v1/tenant/trading",
            json={"trading_enabled": True, "acknowledge_risk": True,
                  "limits": {"max_position_value": 9_999_999}},
            headers=_auth_headers(),
        )  # fmt: skip
        assert too_high.status_code == 422 and "platform maximum" in too_high.json()["detail"]
        trader = client.put(
            "/v1/tenant/trading",
            json={"trading_enabled": True, "acknowledge_risk": True},
            headers=_auth_headers(role="trader"),
        )
        assert trader.status_code == 403  # only the owner

        ok = client.put(
            "/v1/tenant/trading",
            json={"trading_enabled": True, "acknowledge_risk": True,
                  "limits": {"max_position_value": 50_000}},
            headers=_auth_headers(),
        )  # fmt: skip
        assert ok.status_code == 200 and ok.json()["version"] == 1
        on = client.get("/v1/tenant/trading", headers=_auth_headers()).json()
        assert on["trading_enabled"] is True and on["limits"]["max_position_value"] == 50_000


class _CountingQuota:
    """A QuotaService stand-in: allows `allowed` uses, then refuses like the real one."""

    def __init__(self, allowed: int) -> None:
        self.allowed, self.used = allowed, 0

    async def consume(self, ctx: TenantContext, dimension: object, amount: int = 1) -> int:
        from stocksense_quotas import Dimension, QuotaExceeded

        if dimension is Dimension.API_REQUESTS:
            return 0  # the per-minute rate limit is tested elsewhere
        self.used += 1
        if self.used > self.allowed:
            raise QuotaExceeded(dimension, self.allowed, self.used, NOW)  # type: ignore[arg-type]
        return self.used


def test_chat_turns_are_counted_shown_and_refused_over_the_limit() -> None:
    state = _FakeAppState(beliefs=[_belief("INFY", 5, 0.61, 0.1)])
    state.quota = _CountingQuota(allowed=1)  # type: ignore[attr-defined]
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        sid = client.post("/v1/chat/sessions", headers=_auth_headers()).json()["session_id"]
        url = f"/v1/chat/sessions/{sid}/messages"
        first = client.post(url, json={"content": "belief INFY"}, headers=_auth_headers())
        assert first.status_code == 200 and "event: quota" in first.text
        second = client.post(url, json={"content": "belief INFY"}, headers=_auth_headers())
        assert second.status_code == 429 and "chat turns limit" in second.json()["detail"]
        assert "x-quota-reset" in second.headers


def test_deep_analyses_watchlist_size_and_rule_count_have_limits() -> None:
    state = _FakeAppState()
    state.quota = _CountingQuota(allowed=0)  # type: ignore[attr-defined]
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        blocked = client.post("/v1/analysis?symbol=INFY&horizon=5", headers=_auth_headers())
        assert blocked.status_code == 429
        too_many = [f"SYM{i}" for i in range(51)]  # the free plan allows 50
        big = client.put("/v1/watchlist", json={"symbols": too_many}, headers=_auth_headers())
        assert big.status_code == 429 and "symbols watched" in big.json()["detail"]
        ok = client.put("/v1/watchlist", json={"symbols": too_many[:50]}, headers=_auth_headers())
        assert ok.status_code == 200
        for i in range(25):  # fill the plan's 25 rules
            state.alerts_repo.rules.append(  # type: ignore[attr-defined]
                type("R", (), {"rule_id": f"r{i}", "expression": "x", "severity": "info",
                               "cooldown_seconds": 0})()
            )  # fmt: skip
        body = {"rule_id": "one-more", "expression": "belief.derate.5 > 0.40"}
        over = client.post("/v1/alert-rules", json=body, headers=_auth_headers())
        assert over.status_code == 429 and "alert rules limit" in over.json()["detail"]
        replace = {"rule_id": "r3", "expression": "belief.derate.5 > 0.40"}
        assert (
            client.post("/v1/alert-rules", json=replace, headers=_auth_headers()).status_code == 201
        )


def _ask(fake: _FakeAppState, message: str) -> dict[str, Any]:
    app = create_app(fake, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        sid = _new_session(client)
        response = client.post(
            f"/v1/chat/sessions/{sid}/messages",
            json={"content": message},
            headers=_auth_headers(),
        )
    return _sse_events(response.text)[-1][1]  # type: ignore[no-any-return]


def test_stale_screener_and_comparison_answers_also_say_so_and_refresh() -> None:
    old = [
        _belief("INFY", 5, 0.61, 0.12, issue_date=date(2026, 9, 1)),
        _belief("TCS", 5, 0.20, 0.50, issue_date=date(2026, 9, 1)),
    ]
    fake = _FakeAppState(beliefs=old)
    done = _ask(fake, "show the top re-rating names over 5 sessions")
    assert fake.refresh_calls == 1 and any(
        "screener is" in r and "days old" in r for r in done["reasons"]
    )

    fake2 = _FakeAppState(beliefs=old)
    done2 = _ask(fake2, "compare INFY and TCS over 5 sessions")
    assert fake2.refresh_calls == 1 and any("compare is" in r for r in done2["reasons"])


def test_fresh_data_of_any_kind_does_not_trigger_a_refresh() -> None:
    fresh = [_belief("INFY", 5, 0.61, 0.12), _belief("TCS", 5, 0.2, 0.5)]
    fake = _FakeAppState(beliefs=fresh)
    _ask(fake, "show the top re-rating names over 5 sessions")
    _ask(fake, "compare INFY and TCS over 5 sessions")
    assert fake.refresh_calls == 0


def test_a_second_approval_click_is_refused_without_signalling_again() -> None:
    class Repo(_FakeTradingRepo):
        state = "awaiting_approval"

        async def get_proposal(self, ctx: TenantContext, proposal_id: str) -> dict[str, Any] | None:
            row = await super().get_proposal(ctx, proposal_id)
            return None if row is None else {**row, "state": Repo.state}

    state = _FakeAppState(beliefs=[_belief("INFY", 5, 0.61, 0.1)])
    state.trading_repo = Repo()  # type: ignore[assignment]
    original = state.signal_proposal

    async def signal(proposal_id: str, decision: str, by: str) -> None:
        await original(proposal_id, decision, by)
        Repo.state = "approved"  # the workflow moved on after the first signal

    state.signal_proposal = signal  # type: ignore[method-assign]
    app = create_app(state, jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        first = client.post("/v1/proposals/awaiting/approve", headers=_auth_headers(role="trader"))
        second = client.post("/v1/proposals/awaiting/approve", headers=_auth_headers(role="trader"))
    assert first.status_code == 202
    assert second.status_code == 409 and "not awaiting approval" in second.json()["detail"]
    assert len(state.signals) == 1  # the workflow was signalled once


def test_reliability_endpoint_reports_weights_and_tempering_with_their_sample_sizes() -> None:
    app = create_app(_FakeAppState(), jwt_secret=JWT_SECRET)
    with TestClient(app) as client:
        body = client.get("/v1/reliability", headers=_auth_headers()).json()
    assert body["sources"][0] == {
        "source": "technical",
        "horizon": 5,
        "weight": 0.62,
        "n_resolved": 300,
    }
    assert body["tempering"][0]["tau"] == 0.04 and body["as_of"] == "2026-11-17"
