"""Reading a CSV file a person downloaded or typed: headings matched loosely, numbers written the
Indian way, and every bad line reported with its number."""

from __future__ import annotations

import csv
import io
from collections.abc import Mapping, Sequence
from datetime import date, datetime

DATE_FORMATS = ("%Y-%m-%d", "%d-%b-%Y", "%d-%B-%Y", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y")


class BadFile(ValueError):
    pass


def _plain(heading: str) -> str:
    return "".join(c for c in heading.lower() if c.isalnum())


def read_rows(
    text: str, columns: Mapping[str, Sequence[str]], optional: Sequence[str] = ()
) -> list[tuple[int, dict[str, str]]]:
    """Each data line as (line number, {column: value}). `columns` lists, for each column wanted,
    how its heading may begin once spaces and punctuation are dropped."""
    lines = list(csv.reader(io.StringIO(text.removeprefix("﻿"))))
    if not lines:
        raise BadFile("the file is empty")
    headings = [_plain(h) for h in lines[0]]
    found: dict[str, int] = {}
    for name, starts in columns.items():
        for start in starts:
            match = next((i for i, h in enumerate(headings) if h.startswith(start)), None)
            if match is not None:
                found[name] = match
                break
        if name not in found and name not in optional:
            raise BadFile(f"no column for {name!r}; the headings are {', '.join(lines[0])}")
    rows = []
    for number, line in enumerate(lines[1:], start=2):
        if not any(cell.strip() for cell in line):
            continue
        rows.append(
            (number, {n: line[i].strip() if i < len(line) else "" for n, i in found.items()})
        )
    return rows


def parse_date(value: str) -> date:
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), pattern).date()
        except ValueError:
            continue
    raise ValueError(f"not a date: {value!r}")


def parse_number(value: str) -> float | None:
    """None for an empty cell or a dash. Brackets mean a negative figure."""
    cleaned = value.strip().replace(",", "")
    if cleaned in ("", "-", "NA", "N/A"):
        return None
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    try:
        number = float(cleaned)
    except ValueError:
        raise ValueError(f"not a number: {value!r}") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError(f"not a number: {value!r}")
    return number
