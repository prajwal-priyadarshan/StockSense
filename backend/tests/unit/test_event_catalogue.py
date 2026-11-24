"""docs/EVENT-CATALOGUE.md is generated from topics.yaml and the payload registry, and cannot drift.

REMAINING-WORK L-03: a document listing every event, its class and its retention.
"""

from __future__ import annotations

from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from types import ModuleType
from typing import ClassVar

from stocksense_schemas.envelope import EventPayload

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "export_event_catalogue"
DOC = Path(__file__).resolve().parents[3] / "docs" / "EVENT-CATALOGUE.md"


def _load() -> ModuleType:
    loader = SourceFileLoader("export_event_catalogue_script", str(SCRIPT))
    spec = spec_from_loader(loader.name, loader)
    assert spec is not None
    module = module_from_spec(spec)
    loader.exec_module(module)
    return module


class _Tenant(EventPayload):
    EVENT_TYPE: ClassVar[str] = "demo.tenant"
    SCHEMA_VERSION: ClassVar[int] = 2
    TENANT_SCOPED: ClassVar[bool] = True


class _Shared(EventPayload):
    EVENT_TYPE: ClassVar[str] = "demo.shared"


TOPICS = [
    {"name": "demo.tenant", "partitions": 3, "retention_ms": 86_400_000},
    {"name": "demo.tenant.dlq", "partitions": 1, "retention_ms": -1},
    {"name": "demo.shared", "partitions": 6, "retention_ms": 604_800_000},
    {"name": "demo.orphan", "partitions": 1, "retention_ms": 3_600_000},
]
PAYLOADS = {"demo.tenant": _Tenant, "demo.shared": _Shared, "demo.nowhere": _Shared}


def test_each_event_gets_a_row_with_its_class_version_partitions_and_retention() -> None:
    text = _load().build_catalogue(TOPICS, PAYLOADS)
    assert "| `demo.tenant` | T (one workspace) | 2 | 3 | 1 day | yes |" in text
    assert "| `demo.shared` | S (shared) | 1 | 6 | 7 days | no |" in text


def test_a_dead_letter_topic_is_a_column_not_a_row() -> None:
    text = _load().build_catalogue(TOPICS, PAYLOADS)
    assert "`demo.tenant.dlq` |" not in text
    assert "| yes |" in text  # demo.tenant has one


def test_it_names_topics_without_a_payload_and_payloads_without_a_topic() -> None:
    text = _load().build_catalogue(TOPICS, PAYLOADS)
    assert "`demo.orphan`" in text
    assert "`demo.nowhere`" in text


def test_retention_is_written_for_a_person() -> None:
    module = _load()
    assert module.human_retention(-1) == "indefinite"
    assert module.human_retention(3_600_000) == "1 hour"
    assert module.human_retention(86_400_000) == "1 day"
    assert module.human_retention(172_800_000) == "2 days"
    assert module.human_retention(7_200_000) == "2 hours"


def test_the_committed_catalogue_matches_what_the_repository_generates() -> None:
    module = _load()
    assert DOC.read_text() == module.generate(), (
        "docs/EVENT-CATALOGUE.md is out of date: run `uv run scripts/export_event_catalogue`"
    )
