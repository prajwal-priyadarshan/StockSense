import asyncio
import inspect
import uuid
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest
import stocksense_tools.registry as registry
from stocksense_tenancy import Role, TenantContext
from stocksense_tools import TOOL_NAMES, ToolContext, ToolError, call_tool

NOW = datetime(2026, 11, 17, 6, 0, tzinfo=UTC)
BELIEF = {
    "symbol": "INFY", "horizon": 5,
    "probabilities": {"rerate": 0.6, "range": 0.3, "derate": 0.1},
    "no_edge": False, "no_edge_reasons": [], "top_keys": [],
}  # fmt: skip


class Beliefs:
    async def latest_beliefs(self, symbol: str | None = None) -> list[dict[str, Any]]:
        rows = [
            BELIEF,
            {
                **BELIEF,
                "symbol": "TCS",
                "probabilities": {"rerate": 0.2, "range": 0.3, "derate": 0.5},
            },
        ]
        return [r for r in rows if symbol in (None, r["symbol"])]

    async def recent_evidence(self, symbol: str, since: Any) -> list[Any]:
        return [SimpleNamespace(evidence_id="e1", evidence_key="k:strong", source="technical",
                                valid_date=date(2026, 11, 16), cluster_id="c")]  # fmt: skip

    async def evidence_by_id(self, evidence_id: str) -> Any:
        return None


class Nothing:
    async def get_quote(self, symbol: str) -> dict[str, str]:
        return {"ltp": "1500.5"} if symbol == "INFY" else {}

    async def read_bars(self, *a: Any) -> list[Any]:
        return []

    async def resolved_rows(self) -> list[Any]:
        r = SimpleNamespace(
            origin="live", model="ewma_normal", horizon=5, covered_80=True, crps=0.01
        )
        return [r, SimpleNamespace(**{**r.__dict__, "covered_80": False})]

    async def similar_chunks(self, *a: Any, **k: Any) -> list[Any]:
        return []

    async def positions(self, ctx: TenantContext) -> list[dict[str, Any]]:
        return [{"symbol": "INFY", "quantity": 10, "average_price": 1400.0, "realised_pnl": 55.0}]

    async def ranked(self, name: str, horizon: int, limit: int) -> list[dict[str, Any]]:
        return [{"symbol": "TCS", "reasons": ["re-rating lead of 0.40"]}]


def ctx() -> ToolContext:
    n = Nothing()
    return ToolContext(
        ctx=TenantContext(uuid.uuid4(), uuid.uuid4(), Role.OWNER), now=NOW, beliefs=Beliefs(),
        bars=n, live=n, forecasts=n, documents=n, trading=n, lists=n,
    )  # fmt: skip


def run(name: str, **args: Any) -> Any:
    return asyncio.run(call_tool(ctx(), name, args))


def test_there_are_exactly_nine_tools() -> None:
    assert sorted(TOOL_NAMES) == sorted(
        ["get_belief", "get_evidence", "get_quote", "get_bars", "get_calibration",
         "get_screener", "search_documents", "get_holdings", "compare"]
    )  # fmt: skip


def test_an_agent_can_call_nothing_else() -> None:
    for name in ("place_order", "delete_everything", "__import__", "get_belief; drop"):
        with pytest.raises(ToolError, match="unknown tool"):
            run(name)


def test_no_tool_module_function_can_write() -> None:
    """The tools module defines no write, order or delete function and imports no repository."""
    source = inspect.getsource(registry)
    for forbidden in (
        "insert_",
        "save_",
        "delete_",
        "place_order",
        "submit_order",
        "UPDATE ",
        "INSERT ",
    ):
        assert forbidden not in source, forbidden


def test_belief_and_compare_state_numbers_the_narrator_can_cite() -> None:
    one = run("get_belief", symbol="infy", horizon=5)
    assert "re-rating 60%" in one.facts[0]
    both = run("compare", symbols=["INFY", "TCS"], horizon=5)
    assert [r["symbol"] for r in both.data] == ["INFY", "TCS"]  # best lean first


def test_bad_arguments_are_refused_with_a_clear_message() -> None:
    with pytest.raises(ToolError, match="NSE ticker"):
        run("get_belief", symbol="INFY; DROP TABLE")
    with pytest.raises(ToolError, match="horizon"):
        run("get_belief", symbol="INFY", horizon=7)
    with pytest.raises(ToolError, match="2 to 5"):
        run("compare", symbols=["INFY"])
    with pytest.raises(ToolError, match="no live quote"):
        run("get_quote", symbol="TCS")
    with pytest.raises(ToolError, match="list must be"):
        run("get_screener", **{"list": "everything"})


def test_holdings_are_redacted_unless_values_are_asked_for() -> None:
    hidden = run("get_holdings")
    assert (
        hidden.data[0]["average_price"] == "redacted"
        and hidden.data[0]["realised_pnl"] == "redacted"
    )
    shown = run("get_holdings", include_values=True)
    assert shown.data[0]["average_price"] == 1400.0
    assert run("get_holdings", include_values="yes").data[0]["average_price"] == "redacted"


def test_calibration_summarises_coverage() -> None:
    result = run("get_calibration")
    assert result.data[0]["n"] == 2 and result.data[0]["coverage_80"] == 0.5


def test_results_serialise_to_json() -> None:
    assert '"tool": "get_belief"' in run("get_belief", symbol="INFY").to_json()
