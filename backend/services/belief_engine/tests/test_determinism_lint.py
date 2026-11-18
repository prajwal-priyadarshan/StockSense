"""No iteration over an unordered collection in the paths that decide a belief (E-07).

Floating-point sums depend on order, so anything that feeds a probability must be summed in a
fixed order. This scans the belief maths and the engine state for a `for` loop over a set, a
`.keys()`, `.values()` or `.items()` view, or a `set(...)` call that is not wrapped in
`sorted(...)`.
A loop whose order truly cannot affect any output carries `# order-independent` on or beside its
line, which keeps each exception visible in review.
"""

from __future__ import annotations

import ast
from pathlib import Path

import stocksense_belief
import stocksense_belief_engine

SCANNED = [
    Path(stocksense_belief.__file__).parent / "engine.py",
    Path(stocksense_belief.__file__).parent / "lr.py",
    Path(stocksense_belief.__file__).parent / "reliability.py",
    Path(stocksense_belief.__file__).parent / "tempering.py",
    Path(stocksense_belief_engine.__file__).parent / "state.py",
]
VIEWS = {"keys", "values", "items"}


def _unordered(node: ast.expr) -> bool:
    if isinstance(node, ast.Set | ast.SetComp):
        return True
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id in {"set", "frozenset"}:
            return True
        if isinstance(func, ast.Attribute) and func.attr in VIEWS:
            return True
    return False


def _offenders(path: Path) -> list[str]:
    source = path.read_text()
    lines = source.splitlines()
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        iters: list[ast.expr] = []
        if isinstance(node, ast.For | ast.comprehension):
            iters.append(node.iter)
        for it in iters:
            nearby = " ".join(lines[max(0, it.lineno - 3) : it.lineno + 1])  # a wrapped line
            if _unordered(it) and "order-independent" not in nearby:
                found.append(f"{path.name}:{it.lineno}: {lines[it.lineno - 1].strip()}")
    return found


def test_no_unordered_iteration_in_the_belief_paths() -> None:
    offenders = [o for path in SCANNED for o in _offenders(path)]
    assert not offenders, "iterate sorted(...) or mark `# order-independent`:\n" + "\n".join(
        offenders
    )


def test_the_lint_catches_what_it_should(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text(
        "def f(d):\n    for k, v in d.items():\n        pass\n    return [x for x in set(d)]\n"
    )
    assert len(_offenders(bad)) == 2
    ok = tmp_path / "ok.py"
    ok.write_text("def f(d):\n    for k in sorted(d):\n        pass\n")
    assert _offenders(ok) == []
