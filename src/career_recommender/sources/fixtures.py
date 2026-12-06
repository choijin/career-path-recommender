"""Bounded local fixture reading and strict JSON decoding shared by ATS adapters."""

import json
from typing import Any

from career_recommender.domain.contracts import SourceConfig


class FixtureTooLargeError(ValueError):
    """The entire snapshot cannot be read within the configured byte limit."""


def read_fixture(source_config: SourceConfig, max_response_bytes: int) -> bytes:
    with source_config.fixture_path.open("rb") as fixture_file:
        payload = fixture_file.read(max_response_bytes + 1)
    if len(payload) > max_response_bytes:
        raise FixtureTooLargeError("Fixture exceeds the configured response size")
    return payload


def _reject_duplicate_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError("Snapshot contains a duplicate JSON field")
        fields[name] = value
    return fields


def decode_fixture_json(payload: bytes) -> Any:
    return json.loads(payload, object_pairs_hook=_reject_duplicate_fields)
