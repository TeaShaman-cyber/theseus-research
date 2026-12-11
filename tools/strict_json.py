"""Strict decoding, following the Repo Search / Session Search JSON contract."""
from __future__ import annotations

import json
from typing import Any


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant: {value}")


def loads_strict(text: str) -> Any:
    return json.loads(
        text, object_pairs_hook=_unique_object, parse_constant=_reject_constant
    )
