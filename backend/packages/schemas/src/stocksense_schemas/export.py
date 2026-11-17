"""Export/check committed JSON Schemas for every registered event payload (TRD §6.4).

Usage:
    python -m stocksense_schemas.export          # regenerate packages/schemas/exported/*.json
    python -m stocksense_schemas.export --check  # CI mode: fail on an unbumped breaking change
"""

from __future__ import annotations

import argparse
import json
import sys
from importlib import import_module
from pathlib import Path
from typing import Any

from stocksense_schemas.compat import find_breaking_changes
from stocksense_schemas.registry import registered_payloads

EXPORTED_DIR = Path(__file__).resolve().parent.parent.parent / "exported"

# Modules that register payloads as a side effect of import.
_PAYLOAD_MODULES = (
    "stocksense_schemas.config_events",
    "stocksense_schemas.sample_events",
    "stocksense_schemas.market_events",
    "stocksense_schemas.view_events",
)


def _load_all_payload_modules() -> None:
    for module_name in _PAYLOAD_MODULES:
        import_module(module_name)


def _export_path(event_type: str) -> Path:
    return EXPORTED_DIR / f"{event_type}.schema.json"


def _current_exports() -> dict[str, dict[str, Any]]:
    _load_all_payload_modules()
    return {
        event_type: {
            "event_type": event_type,
            "schema_version": payload_cls.SCHEMA_VERSION,
            "json_schema": payload_cls.model_json_schema(),
        }
        for event_type, payload_cls in sorted(registered_payloads().items())
    }


def write_exports() -> None:
    EXPORTED_DIR.mkdir(parents=True, exist_ok=True)
    for event_type, doc in _current_exports().items():
        _export_path(event_type).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")


def check_exports() -> list[str]:
    """Return a list of human-readable failures; empty means the exports are compatible."""
    failures: list[str] = []
    for event_type, new_doc in _current_exports().items():
        path = _export_path(event_type)
        if not path.exists():
            continue  # brand-new event type: nothing to compare against yet

        old_doc = json.loads(path.read_text())
        old_version, new_version = old_doc["schema_version"], new_doc["schema_version"]

        if new_version < old_version:
            failures.append(
                f"{event_type}: schema_version decreased ({old_version} -> {new_version})"
            )
            continue

        if old_doc["json_schema"] == new_doc["json_schema"]:
            continue

        breaks = find_breaking_changes(old_doc["json_schema"], new_doc["json_schema"])
        if breaks and new_version == old_version:
            details = "; ".join(f"{b.field}: {b.reason}" for b in breaks)
            failures.append(
                f"{event_type}: breaking change(s) without a schema_version bump ({details})"
            )
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check only, do not write files")
    args = parser.parse_args()

    if args.check:
        failures = check_exports()
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        if failures:
            return 1
        print("OK: all event schemas are compatible with their committed export.")
        return 0

    write_exports()
    print(f"Wrote schema exports to {EXPORTED_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
