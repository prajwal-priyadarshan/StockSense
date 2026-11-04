"""No service may read the system clock directly (PHASE-01 §6.4.4 / acceptance criteria);
every timer, decay calculation and "as of" query must go through the injected `Clock` instead
(ARCHITECTURE §3.4), so `ReplayClock` can drive the exact same code deterministically.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

_FORBIDDEN_PATTERNS = [
    re.compile(r"\bdatetime\.now\("),
    re.compile(r"\btime\.time\("),
    re.compile(r"\bdate\.today\("),
]

# The Clock implementations themselves must call the system clock; that's their whole job.
_EXEMPT_DIRS = [REPO_ROOT / "packages" / "clock"]

# UUIDv7 embeds a wall-clock timestamp for sortability - that's ID-generation mechanics, not the
# "business time" (decay, schedules, "as of" queries) this rule exists to guard.
_EXEMPT_FILES = [REPO_ROOT / "packages" / "domain" / "src" / "stocksense_domain" / "_uuid7.py"]

_SCAN_DIRS = [REPO_ROOT / "packages", REPO_ROOT / "services"]


def _is_exempt(path: Path) -> bool:
    if path in _EXEMPT_FILES:
        return True
    return any(path.is_relative_to(exempt_dir) for exempt_dir in _EXEMPT_DIRS)


def _iter_source_files() -> list[Path]:
    files = []
    for base in _SCAN_DIRS:
        if not base.exists():
            continue
        for path in base.rglob("*.py"):
            if _is_exempt(path):
                continue
            if "/tests/" in path.as_posix() or path.name.startswith("test_"):
                continue  # tests may legitimately reference real wall-clock time
            files.append(path)
    return files


def test_no_service_code_calls_the_system_clock_directly() -> None:
    violations = []
    for path in _iter_source_files():
        text = path.read_text()
        for pattern in _FORBIDDEN_PATTERNS:
            if pattern.search(text):
                violations.append(f"{path.relative_to(REPO_ROOT)}: matches {pattern.pattern!r}")

    assert not violations, "Use the injected Clock instead of the system clock:\n" + "\n".join(
        violations
    )
