"""Company names to NSE tickers. Exchange filings are titled with the company's registered name
and news writes names rather than tickers, so ticker matching alone finds almost nothing.

A filing belongs to exactly the company that filed it, so its title must match a name in full: a
subsidiary or a namesake is a different company. News is matched on the name appearing in the text,
without the "Limited" ending."""

from __future__ import annotations

import csv
import re
from collections.abc import Mapping, Sequence
from pathlib import Path

from stocksense_documents.tagging import AMBIGUOUS_TICKERS

_APOSTROPHES = re.compile(r"[.'’]")
_SEPARATORS = re.compile(r"[^a-z0-9]+")
_LEGAL_ENDING = " ltd"


def _normalise(name: str) -> str:
    text = _APOSTROPHES.sub("", name.lower().replace("&", " and "))
    words = _SEPARATORS.sub(" ", text).split()
    return " ".join("ltd" if w == "limited" else w for w in words)


class CompanyNames:
    def __init__(self, names: Mapping[str, Sequence[str]]) -> None:
        self.symbols = tuple(names)
        self._filers: dict[str, str] = {}
        self._mentions: list[tuple[str, str]] = []
        for symbol, aliases in names.items():
            for alias in aliases:
                full = _normalise(alias)
                self._filers[full] = symbol
                short = full.removesuffix(_LEGAL_ENDING)
                # A one-word name that is also an ordinary word proves nothing on its own.
                if " " not in short and symbol in AMBIGUOUS_TICKERS:
                    short = full
                self._mentions.append((f" {short} ", symbol))

    def filer(self, title: str) -> str | None:
        """The company a filing with this title belongs to, if it is one of these."""
        return self._filers.get(_normalise(title))

    def mentioned(self, text: str) -> list[str]:
        """Every company whose name appears in `text`."""
        padded = f" {_normalise(text)} "
        return sorted({symbol for name, symbol in self._mentions if name in padded})


def load_company_names(path: Path) -> CompanyNames:
    """Reads `symbol,name[,other name...]` rows."""
    with path.open(encoding="utf-8", newline="") as handle:
        rows = [r for r in csv.reader(handle) if r and not r[0].startswith("#")]
    return CompanyNames({row[0]: tuple(n.strip() for n in row[1:] if n.strip()) for row in rows})
