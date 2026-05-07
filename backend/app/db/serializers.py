from __future__ import annotations

from typing import Any

try:
    from bson import ObjectId  # type: ignore
except Exception:  # pragma: no cover
    ObjectId = None  # type: ignore


def _convert_value(value: Any) -> Any:
    if ObjectId is not None and isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, dict):
        return serialize_mongo_doc(value)
    if isinstance(value, list):
        return [
            _convert_value(item)
            for item in value
        ]
    return value


def serialize_mongo_doc(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    if doc is None:
        return None

    out: dict[str, Any] = {}
    for key, value in doc.items():
        if key == "_id":
            out["id"] = _convert_value(value)
        else:
            out[key] = _convert_value(value)
    return out


def serialize_mongo_list(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [serialize_mongo_doc(doc) for doc in docs if doc is not None]
