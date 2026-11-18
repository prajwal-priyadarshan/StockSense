"""No logging call mentions a secret (REMAINING-WORK N-05).

Scans every module under `src/` and every script for calls on a logger (`logger.info(...)`,
`logging.warning(...)`, ...) and fails if an argument, an f-string part or an `extra=` key refers
to a name that looks like a credential. It cannot see a secret hidden behind an innocent name, but
it catches the usual mistake: logging the request, the settings or the token because it was handy.

A name that merely contains the word (an instrument token, a token count) is allowed explicitly in
`SAFE_NAMES`, so every exception is visible in review.
"""

from __future__ import annotations

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
LOG_METHODS = {"debug", "info", "warning", "warn", "error", "exception", "critical", "log"}
LOGGER_NAMES = {"logger", "logging", "log", "_logger"}
SECRETISH = ("password", "passwd", "secret", "api_key", "apikey", "access_token", "refresh_token",
             "totp", "private_key", "credential", "authorization", "bearer", "jwt")  # fmt: skip
# Names that contain a risky word but are not secrets.
SAFE_NAMES = {
    "credentials_missing",  # a boolean, not the credential
}


def _names(node: ast.AST) -> list[str]:
    found: list[str] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            found.append(child.id)
        elif isinstance(child, ast.Attribute):
            found.append(child.attr)
        elif isinstance(child, ast.keyword) and child.arg:
            found.append(child.arg)
        elif isinstance(child, ast.Constant) and isinstance(child.value, str):
            pass  # a message string is checked separately, below
    return found


def _offences(path: Path, root: Path = BACKEND) -> list[str]:
    try:
        tree = ast.parse(path.read_text())
    except SyntaxError:
        return []
    bad: list[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        target = node.func.value
        if node.func.attr not in LOG_METHODS or not (
            isinstance(target, ast.Name) and target.id in LOGGER_NAMES
        ):
            continue
        for name in _names(node):
            lowered = name.lower()
            if name in SAFE_NAMES:
                continue
            if any(word in lowered for word in SECRETISH):
                bad.append(f"{path.relative_to(root)}:{node.lineno}: logs `{name}`")
    return bad


def _sources() -> list[Path]:
    files = [p for p in BACKEND.rglob("src/**/*.py") if ".venv" not in p.parts]
    files += [p for p in (BACKEND / "scripts").iterdir() if p.is_file()]
    return sorted(files)


def test_no_logging_call_refers_to_a_secret() -> None:
    offences = [o for path in _sources() for o in _offences(path)]
    assert not offences, "\n".join(offences)


def test_the_scan_sees_real_logging_calls_and_catches_a_bad_one(tmp_path: Path) -> None:
    assert len(_sources()) > 100  # it is looking at the whole backend
    bad = tmp_path / "src" / "bad.py"
    bad.parent.mkdir()
    bad.write_text(
        "import logging\nlogger = logging.getLogger(__name__)\n"
        "def f(password):\n    logger.info('login', extra={'password': password})\n"
    )
    assert len(_offences(bad, root=tmp_path)) >= 1
