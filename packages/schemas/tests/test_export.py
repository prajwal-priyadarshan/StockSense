import json
from typing import ClassVar

from stocksense_schemas.envelope import EventPayload
from stocksense_schemas.export import check_exports


def test_committed_exports_are_currently_compatible() -> None:
    """Guards against a payload changing without `python -m stocksense_schemas.export` being
    re-run — the same check CI runs (PHASE-01 §6.5.3)."""
    assert check_exports() == []


def test_check_exports_flags_breaking_change_without_version_bump(tmp_path, monkeypatch) -> None:
    import stocksense_schemas.export as export_module

    class FakePayload(EventPayload):
        EVENT_TYPE: ClassVar[str] = "fake.event"
        a: str

    monkeypatch.setattr(export_module, "EXPORTED_DIR", tmp_path)
    monkeypatch.setattr(export_module, "registered_payloads", lambda: {"fake.event": FakePayload})
    monkeypatch.setattr(export_module, "_load_all_payload_modules", lambda: None)

    export_module.write_exports()

    # Simulate a breaking change (field removed) with schema_version left unbumped.
    class FakePayloadBroken(EventPayload):
        EVENT_TYPE: ClassVar[str] = "fake.event"
        b: str

    monkeypatch.setattr(
        export_module, "registered_payloads", lambda: {"fake.event": FakePayloadBroken}
    )
    failures = export_module.check_exports()
    assert len(failures) == 1
    assert "fake.event" in failures[0]


def test_check_exports_allows_breaking_change_with_version_bump(tmp_path, monkeypatch) -> None:
    import stocksense_schemas.export as export_module

    class FakePayload(EventPayload):
        EVENT_TYPE: ClassVar[str] = "fake.event"
        a: str

    monkeypatch.setattr(export_module, "EXPORTED_DIR", tmp_path)
    monkeypatch.setattr(export_module, "registered_payloads", lambda: {"fake.event": FakePayload})
    monkeypatch.setattr(export_module, "_load_all_payload_modules", lambda: None)
    export_module.write_exports()

    class FakePayloadV2(EventPayload):
        EVENT_TYPE: ClassVar[str] = "fake.event"
        SCHEMA_VERSION: ClassVar[int] = 2
        b: str

    monkeypatch.setattr(export_module, "registered_payloads", lambda: {"fake.event": FakePayloadV2})
    assert export_module.check_exports() == []


def test_export_file_shape(tmp_path, monkeypatch) -> None:
    import stocksense_schemas.export as export_module

    class FakePayload(EventPayload):
        EVENT_TYPE: ClassVar[str] = "fake.event"
        a: str

    monkeypatch.setattr(export_module, "EXPORTED_DIR", tmp_path)
    monkeypatch.setattr(export_module, "registered_payloads", lambda: {"fake.event": FakePayload})
    monkeypatch.setattr(export_module, "_load_all_payload_modules", lambda: None)
    export_module.write_exports()

    doc = json.loads((tmp_path / "fake.event.schema.json").read_text())
    assert doc["event_type"] == "fake.event"
    assert doc["schema_version"] == 1
    assert "properties" in doc["json_schema"]
