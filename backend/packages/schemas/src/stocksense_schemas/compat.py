"""Breaking-change detection between two JSON Schema exports (TRD §6.4).

Convention: additive changes keep the same `schema_version`; breaking changes must increment it.
This is a pragmatic, field-level heuristic — not a full JSON Schema compatibility checker — scoped
to what `export.py --check` needs to catch: removed fields, changed field types, and newly
required fields with no prior default.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class BreakingChange:
    field: str
    reason: str


def find_breaking_changes(
    old_schema: dict[str, Any], new_schema: dict[str, Any]
) -> list[BreakingChange]:
    """Compare two JSON Schemas produced by the same payload's `model_json_schema()` output."""
    old_props: dict[str, Any] = old_schema.get("properties", {})
    new_props: dict[str, Any] = new_schema.get("properties", {})
    old_required: set[str] = set(old_schema.get("required", []))
    new_required: set[str] = set(new_schema.get("required", []))

    breaks: list[BreakingChange] = []

    for name in old_props:
        if name not in new_props:
            breaks.append(BreakingChange(name, "field removed"))
            continue
        old_shape = _comparable_shape(old_props[name])
        new_shape = _comparable_shape(new_props[name])
        if old_shape != new_shape:
            breaks.append(
                BreakingChange(name, f"field type changed ({old_shape!r} -> {new_shape!r})")
            )

    newly_required = new_required - old_required
    for name in newly_required:
        if name not in old_props:
            breaks.append(BreakingChange(name, "new required field with no prior default"))

    return breaks


def _comparable_shape(prop_schema: dict[str, Any]) -> tuple[Any, ...]:
    """Reduce a property's schema to the parts that matter for wire compatibility."""
    return (
        prop_schema.get("type"),
        prop_schema.get("$ref"),
        prop_schema.get("enum"),
        prop_schema.get("format"),
    )
