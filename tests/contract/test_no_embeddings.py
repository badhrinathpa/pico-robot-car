"""Face embeddings never cross the wire: no contract field is a long number array."""

from __future__ import annotations

from typing import Any

import pytest

from pico_contracts.registry import json_schemas

MAX_NUMERIC_TUPLE = 4  # bbox (4) and grayscale (3) are the only numeric tuples allowed


def _is_numeric(schema: dict[str, Any]) -> bool:
    return schema.get("type") in {"number", "integer"}


def _numeric_array_violation(node: dict[str, Any]) -> bool:
    if node.get("type") != "array":
        return False
    items = node.get("items")
    if isinstance(items, dict) and _is_numeric(items):
        return True  # unbounded list[float] / list[int]
    prefix = node.get("prefixItems", [])
    return len(prefix) > MAX_NUMERIC_TUPLE and all(_is_numeric(p) for p in prefix)


def _walk(node: Any) -> list[dict[str, Any]]:
    if isinstance(node, dict):
        found = [node] if _numeric_array_violation(node) else []
        return found + [hit for child in node.values() for hit in _walk(child)]
    if isinstance(node, list):
        return [hit for child in node for hit in _walk(child)]
    return []


@pytest.mark.parametrize(("name", "schema"), sorted(json_schemas().items()))
def test_no_numeric_arrays(name: str, schema: dict[str, Any]) -> None:
    assert _walk(schema) == [], f"{name} has a numeric array field (embedding leak risk)"


def test_detector_catches_an_embedding_field() -> None:
    embedding = {"type": "array", "items": {"type": "number"}}
    assert _walk({"properties": {"vec": embedding}}) == [embedding]


def test_detector_allows_a_bbox_tuple() -> None:
    bbox = {"type": "array", "prefixItems": [{"type": "number"}] * 4}
    assert _walk(bbox) == []
