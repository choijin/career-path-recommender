"""Fixture-only Greenhouse adapter; this module never makes network requests."""

import json
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from career_recommender.domain.contracts import FetchResult, SourceConfig, SourceJob
from career_recommender.ingestion.normalize import normalize_greenhouse_job


def _reject_duplicate_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Do not silently accept ambiguous JSON objects with repeated field names."""
    fields: dict[str, Any] = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError("Snapshot contains a duplicate JSON field")
        fields[name] = value
    return fields


class GreenhouseFixtureSource:
    """Read a bounded synthetic snapshot using the production source contract."""

    def __init__(self, max_response_bytes: int = 5_000_000) -> None:
        if max_response_bytes < 1:
            raise ValueError("max_response_bytes must be positive")
        self.max_response_bytes = max_response_bytes

    def fetch_board(self, source_config: SourceConfig) -> FetchResult:
        fetched_at = datetime.now(UTC)
        if not source_config.is_fixture:
            raise ValueError("Live Greenhouse sources are not enabled in this slice")
        if source_config.provider != "greenhouse":
            raise ValueError("Greenhouse adapter requires a Greenhouse source")
        if not source_config.enabled:
            raise ValueError("Disabled sources cannot be fetched")

        try:
            with source_config.fixture_path.open("rb") as fixture_file:
                raw_payload = fixture_file.read(self.max_response_bytes + 1)
        except OSError:
            return FetchResult(
                records=[],
                raw_payload=None,
                fetched_at=fetched_at,
                status="failed",
                complete=False,
                error_category="fixture_read_error",
                invalid_count=0,
                duplicate_count=0,
            )
        if len(raw_payload) > self.max_response_bytes:
            return FetchResult(
                records=[],
                raw_payload=None,
                fetched_at=fetched_at,
                status="failed",
                complete=False,
                error_category="response_too_large",
                invalid_count=0,
                duplicate_count=0,
            )

        try:
            payload = json.loads(raw_payload, object_pairs_hook=_reject_duplicate_fields)
        except (ValueError, UnicodeDecodeError):
            return self._invalid_envelope(raw_payload, fetched_at)
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            return self._invalid_envelope(raw_payload, fetched_at)

        records: list[SourceJob] = []
        seen_job_ids: set[str] = set()
        invalid_count = 0
        duplicate_count = 0
        for record in payload["jobs"]:
            try:
                if not isinstance(record, dict):
                    raise ValueError("Greenhouse job must be an object")
                normalized_job = normalize_greenhouse_job(record, source_config.employer)
            except (ValueError, TypeError, ValidationError):
                invalid_count += 1
                continue
            if normalized_job.external_job_id in seen_job_ids:
                duplicate_count += 1
                continue
            records.append(normalized_job)
            seen_job_ids.add(normalized_job.external_job_id)

        metadata: Any = payload.get("meta")
        reported_total = metadata.get("total") if isinstance(metadata, dict) else None
        complete = (
            type(reported_total) is int
            and reported_total == len(payload["jobs"])
            and invalid_count == 0
            and duplicate_count == 0
        )
        error_category = None
        if invalid_count:
            error_category = "invalid_records"
        elif duplicate_count:
            error_category = "duplicate_source_keys"
        elif not complete:
            error_category = "incomplete_snapshot"
        return FetchResult(
            records=records,
            raw_payload=raw_payload,
            fetched_at=fetched_at,
            status="succeeded" if complete else "partial",
            complete=complete,
            error_category=error_category,
            invalid_count=invalid_count,
            duplicate_count=duplicate_count,
        )

    @staticmethod
    def _invalid_envelope(raw_payload: bytes, fetched_at: datetime) -> FetchResult:
        return FetchResult(
            records=[],
            raw_payload=raw_payload,
            fetched_at=fetched_at,
            status="failed",
            complete=False,
            error_category="invalid_envelope",
            invalid_count=0,
            duplicate_count=0,
        )
