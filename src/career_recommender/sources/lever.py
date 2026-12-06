"""Offline Lever adapter. Its raw fixture is the documented JSON postings array."""

from datetime import UTC, datetime

from career_recommender.domain.contracts import FetchResult, SourceConfig, SourceJob
from career_recommender.ingestion.lever import normalize_lever_job
from career_recommender.sources.fixtures import (
    FixtureTooLargeError,
    decode_fixture_json,
    read_fixture,
)


class LeverFixtureSource:
    def __init__(self, max_response_bytes: int = 5_000_000) -> None:
        if max_response_bytes < 1:
            raise ValueError("max_response_bytes must be positive")
        self.max_response_bytes = max_response_bytes

    def fetch_board(self, source_config: SourceConfig) -> FetchResult:
        if (
            not source_config.is_fixture
            or source_config.provider != "lever"
            or not source_config.enabled
        ):
            raise ValueError("Lever adapter requires an enabled Lever fixture source")
        fetched_at = datetime.now(UTC)
        try:
            raw_payload = read_fixture(source_config, self.max_response_bytes)
        except (OSError, FixtureTooLargeError) as error:
            return FetchResult(
                fetched_at=fetched_at,
                status="failed",
                error_category="response_too_large"
                if isinstance(error, FixtureTooLargeError)
                else "fixture_read_error",
            )
        try:
            payload = decode_fixture_json(raw_payload)
            if not isinstance(payload, list):
                raise ValueError("Lever snapshot must be a postings array")
        except (ValueError, UnicodeDecodeError):
            return FetchResult(
                raw_payload=raw_payload,
                fetched_at=fetched_at,
                status="failed",
                error_category="invalid_envelope",
            )

        records: list[SourceJob] = []
        seen_ids: set[str] = set()
        invalid_count = duplicate_count = 0
        for record in payload:
            try:
                if not isinstance(record, dict):
                    raise ValueError("Lever posting must be an object")
                normalized = normalize_lever_job(record, source_config.employer)
            except (ValueError, TypeError):
                invalid_count += 1
                continue
            if normalized.external_job_id in seen_ids:
                duplicate_count += 1
                continue
            records.append(normalized)
            seen_ids.add(normalized.external_job_id)

        complete = source_config.fixture_is_complete and not invalid_count and not duplicate_count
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
