"""Class T events carry a tenant; class S events never do (L-02, A-54)."""

from stocksense_schemas.registry import registered_payloads


def test_every_payload_is_either_tenant_scoped_with_a_required_tenant_id_or_has_none() -> None:
    payloads = registered_payloads()
    assert payloads, "the registry is empty"
    for event_type, cls in payloads.items():
        field = cls.model_fields.get("tenant_id")
        if cls.TENANT_SCOPED:
            assert field is not None, f"{event_type} is tenant scoped but has no tenant_id"
            assert field.is_required(), f"{event_type}: tenant_id must be required, not defaulted"
        else:
            assert field is None, f"{event_type} carries tenant_id but is not marked TENANT_SCOPED"


def test_the_known_workspace_events_are_marked() -> None:
    assert registered_payloads()["alert.triggered"].TENANT_SCOPED is True
    assert registered_payloads()["belief.updated"].TENANT_SCOPED is False
