"""The nine tools an agent may call, and nothing else (F-36).

Every tool is read-only and typed. None writes, places an order, or reaches outside the data the
caller may see; each takes the caller's `TenantContext` through `ToolContext`, and the one tool
that touches tenant-owned data (`get_holdings`) redacts money values unless asked not to. The model
never supplies a tenant or a path: it supplies the arguments in each tool's schema and the registry
validates them. `call_tool` refuses any name not in `TOOL_NAMES`, so an agent that invents a tool
gets an error, not an action.

The ports are `Protocol`s over the repositories, so the tools are tested without a database.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final, Protocol

from stocksense_documents.embedding import EMBEDDING_MODEL, embed
from stocksense_tenancy import TenantContext

MAX_BARS: Final = 250
MAX_CHUNKS: Final = 10
HORIZONS: Final = (1, 5, 20)
LISTS: Final = (
    "strongest_calibrated_setups",
    "belief_shift_15m",
    "regime_unusual_activity",
    "evidence_trend_conflict",
    "no_edge_universe",
)


class ToolError(Exception):
    """A refused or failed call. The message is safe to show the model."""


class BeliefsPort(Protocol):
    async def latest_beliefs(self, symbol: str | None = None) -> list[dict[str, Any]]: ...
    async def recent_evidence(self, symbol: str, since: Any) -> list[Any]: ...
    async def evidence_by_id(self, evidence_id: str) -> Any | None: ...


class BarsPort(Protocol):
    async def read_bars(
        self, interval: str, symbol: Any, start: datetime, end: datetime
    ) -> list[Any]: ...


class LivePort(Protocol):
    async def get_quote(self, symbol: str) -> dict[str, str]: ...


class ForecastsPort(Protocol):
    async def resolved_rows(self) -> list[Any]: ...


class DocumentsPort(Protocol):
    async def similar_chunks(
        self, embedding: list[float], *, embedding_model: str, limit: int, symbol: str | None
    ) -> list[Any]: ...


class TradingPort(Protocol):
    async def positions(self, ctx: TenantContext) -> list[dict[str, Any]]: ...


class RankedListsPort(Protocol):
    async def ranked(self, name: str, horizon: int, limit: int) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class ToolContext:
    ctx: TenantContext
    now: datetime
    beliefs: BeliefsPort
    bars: BarsPort
    live: LivePort
    forecasts: ForecastsPort
    documents: DocumentsPort
    trading: TradingPort
    lists: RankedListsPort
    symbol_type: Callable[[str], Any] = field(default=lambda s: s)


@dataclass(frozen=True)
class ToolResult:
    tool: str
    data: Any
    facts: tuple[str, ...] = ()  # sentences with their numbers formatted, for the Narrator

    def to_json(self) -> str:
        return json.dumps({"tool": self.tool, "data": self.data}, default=str, sort_keys=True)


def _symbol(args: Mapping[str, Any]) -> str:
    value = args.get("symbol")
    if not isinstance(value, str) or not value.replace("&", "").replace("-", "").isalnum():
        raise ToolError("symbol must be an NSE ticker such as INFY")
    return value.upper()


def _horizon(args: Mapping[str, Any], default: int = 5) -> int:
    value = args.get("horizon", default)
    if value not in HORIZONS:
        raise ToolError(f"horizon must be one of {list(HORIZONS)} trading sessions")
    return int(value)


def _bounded(args: Mapping[str, Any], name: str, default: int, low: int, high: int) -> int:
    value = args.get(name, default)
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise ToolError(f"{name} must be an integer from {low} to {high}")
    return value


async def get_belief(c: ToolContext, args: Mapping[str, Any]) -> ToolResult:
    symbol, horizon = _symbol(args), _horizon(args)
    rows = [b for b in await c.beliefs.latest_beliefs(symbol) if b["horizon"] == horizon]
    if not rows:
        raise ToolError(f"no belief for {symbol} at {horizon} sessions")
    b = rows[0]
    p = b["probabilities"]
    facts = [
        f"{symbol} over {horizon} sessions: re-rating {p['rerate']:.0%}, range {p['range']:.0%}, "
        f"de-rating {p['derate']:.0%}."
    ]
    facts += [f"No edge: {reason}." for reason in b["no_edge_reasons"]]
    return ToolResult("get_belief", b, tuple(facts))


async def get_evidence(c: ToolContext, args: Mapping[str, Any]) -> ToolResult:
    symbol = _symbol(args)
    if "evidence_id" in args:
        row = await c.beliefs.evidence_by_id(str(args["evidence_id"]))
        if row is None:
            raise ToolError("no such evidence")
        rows = [row]
    else:
        days = _bounded(args, "days", 30, 1, 120)
        rows = await c.beliefs.recent_evidence(symbol, (c.now - timedelta(days=days)).date())
    data = [
        {
            "evidence_id": r.evidence_id, "key": r.evidence_key, "source": r.source,
            "valid_date": r.valid_date.isoformat(), "cluster_id": r.cluster_id,
        }
        for r in rows
    ]  # fmt: skip
    facts = tuple(f"{d['key']} on {d['valid_date']} ({d['source']})." for d in data)
    return ToolResult("get_evidence", data, facts)


async def get_quote(c: ToolContext, args: Mapping[str, Any]) -> ToolResult:
    symbol = _symbol(args)
    quote = await c.live.get_quote(symbol)
    if not quote:
        raise ToolError(f"no live quote for {symbol} right now")
    return ToolResult("get_quote", quote, (f"{symbol} last traded at {quote.get('ltp')}.",))


async def get_bars(c: ToolContext, args: Mapping[str, Any]) -> ToolResult:
    symbol = _symbol(args)
    count = _bounded(args, "count", 20, 1, MAX_BARS)
    interval = args.get("interval", "1d")
    if interval not in ("1d", "1m"):
        raise ToolError("interval must be 1d or 1m")
    span = timedelta(days=count * 2 + 10) if interval == "1d" else timedelta(days=5)
    bars = await c.bars.read_bars(interval, c.symbol_type(symbol), c.now - span, c.now)
    bars = bars[-count:]
    data = [
        {"start": b.bar_start.isoformat(), "open": b.open, "high": b.high, "low": b.low,
         "close": b.close, "volume": b.volume}
        for b in bars
    ]  # fmt: skip
    return ToolResult("get_bars", data)


async def get_calibration(c: ToolContext, args: Mapping[str, Any]) -> ToolResult:
    rows = [r for r in await c.forecasts.resolved_rows() if r.origin == "live"]
    groups: dict[tuple[str, int], list[Any]] = {}
    for r in rows:
        groups.setdefault((r.model, r.horizon), []).append(r)
    data = []
    for (model, horizon), items in sorted(groups.items()):
        n = len(items)
        data.append(
            {
                "model": model, "horizon": horizon, "n": n,
                "coverage_80": sum(1 for i in items if i.covered_80) / n,
                "mean_crps": sum(i.crps for i in items) / n,
            }
        )  # fmt: skip
    facts = tuple(
        f"{d['model']} at {d['horizon']} sessions: 80% interval covered {d['coverage_80']:.0%} "
        f"of {d['n']} resolved forecasts."
        for d in data
    )
    return ToolResult("get_calibration", data, facts)


async def get_screener(c: ToolContext, args: Mapping[str, Any]) -> ToolResult:
    name = args.get("list", "strongest_calibrated_setups")
    if name not in LISTS:
        raise ToolError(f"list must be one of {list(LISTS)}")
    horizon, limit = _horizon(args), _bounded(args, "limit", 10, 1, 50)
    items = await c.lists.ranked(str(name), horizon, limit)
    facts = tuple(f"{i['symbol']}: {'; '.join(i['reasons'][:2])}." for i in items)
    return ToolResult("get_screener", items, facts)


async def search_documents(c: ToolContext, args: Mapping[str, Any]) -> ToolResult:
    query = args.get("query")
    if not isinstance(query, str) or not 2 <= len(query) <= 300:
        raise ToolError("query must be text of 2 to 300 characters")
    limit = _bounded(args, "limit", 5, 1, MAX_CHUNKS)
    symbol = _symbol(args) if "symbol" in args else None
    found = await c.documents.similar_chunks(
        embed(query), embedding_model=EMBEDDING_MODEL, limit=limit, symbol=symbol
    )
    data = [
        {"chunk_id": f.chunk_id, "title": f.title, "url": f.url, "text": f.chunk_text,
         "distance": f.distance}
        for f in found
    ]  # fmt: skip
    return ToolResult("search_documents", data)


async def get_holdings(c: ToolContext, args: Mapping[str, Any]) -> ToolResult:
    """The caller's own positions. Money values are redacted unless `include_values` is true, so
    a prompt carries what the question needs and no more."""
    reveal = args.get("include_values", False) is True
    rows = await c.trading.positions(c.ctx)
    data = []
    for r in rows:
        item: dict[str, Any] = {"symbol": r["symbol"], "quantity": r["quantity"]}
        if reveal:
            item["average_price"] = r.get("average_price")
            item["realised_pnl"] = r.get("realised_pnl")
        else:
            item["average_price"] = item["realised_pnl"] = "redacted"
        data.append(item)
    return ToolResult(
        "get_holdings", data, tuple(f"Holds {d['quantity']} {d['symbol']}." for d in data)
    )


async def compare(c: ToolContext, args: Mapping[str, Any]) -> ToolResult:
    symbols = args.get("symbols")
    if not isinstance(symbols, Sequence) or isinstance(symbols, str) or not 2 <= len(symbols) <= 5:
        raise ToolError("symbols must be a list of 2 to 5 tickers")
    horizon = _horizon(args)
    rows = []
    for s in symbols:
        belief = await get_belief(c, {"symbol": s, "horizon": horizon})
        rows.append({"symbol": str(s).upper(), **belief.data})
    rows.sort(
        key=lambda r: (-(r["probabilities"]["rerate"] - r["probabilities"]["derate"]), r["symbol"])
    )
    facts = tuple(
        f"{r['symbol']}: re-rating {r['probabilities']['rerate']:.0%}, "
        f"de-rating {r['probabilities']['derate']:.0%}."
        for r in rows
    )
    return ToolResult("compare", rows, facts)


Tool = Callable[[ToolContext, Mapping[str, Any]], Awaitable[ToolResult]]

_TOOLS: Final[dict[str, tuple[Tool, str]]] = {
    "get_belief": (
        get_belief,
        "The belief for a symbol and horizon: probabilities and no-edge reasons.",
    ),
    "get_evidence": (get_evidence, "Recent evidence for a symbol, or one piece by evidence_id."),
    "get_quote": (get_quote, "The latest live quote for a symbol."),
    "get_bars": (get_bars, "Recent price bars (1d or 1m) for a symbol."),
    "get_calibration": (get_calibration, "How often forecast intervals contained the outcome."),
    "get_screener": (get_screener, "One of the five ranked lists."),
    "search_documents": (
        search_documents,
        "Search stored news and filings, optionally per symbol.",
    ),
    "get_holdings": (get_holdings, "Your own positions; money values redacted by default."),
    "compare": (compare, "Compare the beliefs of two to five symbols."),
}
TOOL_NAMES: Final[tuple[str, ...]] = tuple(_TOOLS)


def tool_specs() -> list[dict[str, str]]:
    """What to tell the model: each tool's name and what it does."""
    return [{"name": name, "description": desc} for name, (_, desc) in _TOOLS.items()]


async def call_tool(c: ToolContext, name: str, args: Mapping[str, Any]) -> ToolResult:
    """Run one tool. An unknown name is refused, never guessed at."""
    entry = _TOOLS.get(name)
    if entry is None:
        raise ToolError(f"unknown tool {name!r}; the tools are {list(TOOL_NAMES)}")
    if not isinstance(args, Mapping):
        raise ToolError("arguments must be an object")
    return await entry[0](c, args)
