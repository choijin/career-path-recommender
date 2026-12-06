"""Source safety and normalization checks use only synthetic local data."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from career_recommender.domain.contracts import SourceConfig
from career_recommender.ingestion.normalize import normalize_html, normalize_url
from career_recommender.sources.greenhouse import GreenhouseFixtureSource

FIXTURE_DIRECTORY = Path(__file__).parents[1] / "fixtures" / "greenhouse"


def source_config(fixture_path: Path) -> SourceConfig:
    return SourceConfig(
        provider="greenhouse",
        board_id="synthetic-example",
        employer="Synthetic Example Employer",
        config_version="1",
        is_fixture=True,
        fixture_path=fixture_path,
        enabled=True,
        career_url="https://careers.synthetic-example.invalid",
        verification_notes="Synthetic data only; no live source verified.",
    )


def test_complete_fixture_keeps_distinct_jobs_with_same_title() -> None:
    result = GreenhouseFixtureSource().fetch_board(
        source_config(FIXTURE_DIRECTORY / "complete.json")
    )

    assert result.status == "succeeded"
    assert result.complete is True
    assert result.invalid_count == result.duplicate_count == 0
    assert [record.external_job_id for record in result.records] == ["1001", "1002"]
    assert result.records[0].title == result.records[1].title
    assert result.raw_payload == (FIXTURE_DIRECTORY / "complete.json").read_bytes()
    assert result.fetched_at.utcoffset().total_seconds() == 0


def test_normalization_preserves_unknown_publication_and_original_fields() -> None:
    result = GreenhouseFixtureSource().fetch_board(
        source_config(FIXTURE_DIRECTORY / "complete.json")
    )
    record = result.records[0]

    assert record.published_at is None
    assert record.source_updated_at == datetime(2026, 12, 1, 15, tzinfo=UTC)
    assert record.locations == ["Dallas, TX"]
    assert record.description_text == (
        "Responsibilities\nBuild and deploy Python model services.\n"
        "Requirements\nPython and SQL experience."
    )
    assert record.original_fields["requisition_id"] == "SYNTHETIC-001"
    assert record.provenance["published_at"]["method"] == "unknown"
    assert record.provenance["title"]["field"] == "title"


@pytest.mark.parametrize(
    ("fixture_name", "status", "complete", "invalid_count", "error_category"),
    [
        ("empty.json", "succeeded", True, 0, None),
        ("partial.json", "partial", False, 0, "incomplete_snapshot"),
        ("malformed.json", "partial", False, 1, "invalid_records"),
    ],
)
def test_snapshot_completeness(
    fixture_name: str,
    status: str,
    complete: bool,
    invalid_count: int,
    error_category: str | None,
) -> None:
    result = GreenhouseFixtureSource().fetch_board(source_config(FIXTURE_DIRECTORY / fixture_name))

    assert result.status == status
    assert result.complete is complete
    assert result.invalid_count == invalid_count
    assert result.error_category == error_category
    assert result.records == []


def test_duplicate_source_keys_make_snapshot_partial(tmp_path: Path) -> None:
    payload = json.loads((FIXTURE_DIRECTORY / "complete.json").read_text())
    payload["jobs"].append(payload["jobs"][0])
    payload["meta"]["total"] = 3
    fixture_path = tmp_path / "duplicates.json"
    fixture_path.write_text(json.dumps(payload))

    result = GreenhouseFixtureSource().fetch_board(source_config(fixture_path))

    assert result.status == "partial"
    assert result.complete is False
    assert result.duplicate_count == 1
    assert len(result.records) == 2


@pytest.mark.parametrize("metadata", [None, {}, {"total": True}, {"total": "0"}])
def test_missing_or_invalid_total_is_never_complete(tmp_path: Path, metadata: object) -> None:
    fixture_path = tmp_path / "unknown-total.json"
    fixture_path.write_text(json.dumps({"jobs": [], "meta": metadata}))

    result = GreenhouseFixtureSource().fetch_board(source_config(fixture_path))

    assert result.status == "partial"
    assert result.complete is False


@pytest.mark.parametrize(
    "payload",
    [b"not json", b"[]", b'{"jobs": null}', b"\xff", b'{"jobs": [], "jobs": []}'],
)
def test_invalid_envelope_is_failed_with_raw_evidence(tmp_path: Path, payload: bytes) -> None:
    fixture_path = tmp_path / "invalid.json"
    fixture_path.write_bytes(payload)

    result = GreenhouseFixtureSource().fetch_board(source_config(fixture_path))

    assert result.status == "failed"
    assert result.complete is False
    assert result.error_category == "invalid_envelope"
    assert result.raw_payload == payload


def test_missing_fixture_fails_without_raw_payload(tmp_path: Path) -> None:
    result = GreenhouseFixtureSource().fetch_board(source_config(tmp_path / "missing.json"))

    assert result.status == "failed"
    assert result.error_category == "fixture_read_error"
    assert result.raw_payload is None


def test_response_limit_does_not_return_a_truncated_snapshot() -> None:
    result = GreenhouseFixtureSource(max_response_bytes=10).fetch_board(
        source_config(FIXTURE_DIRECTORY / "complete.json")
    )

    assert result.status == "failed"
    assert result.error_category == "response_too_large"
    assert result.raw_payload is None
    assert result.records == []


def test_live_source_is_rejected_before_reading() -> None:
    config = source_config(FIXTURE_DIRECTORY / "complete.json").model_copy(
        update={"is_fixture": False}
    )

    with pytest.raises(ValueError, match="Live Greenhouse"):
        GreenhouseFixtureSource().fetch_board(config)


def test_disabled_source_is_rejected() -> None:
    config = source_config(FIXTURE_DIRECTORY / "complete.json").model_copy(
        update={"enabled": False}
    )

    with pytest.raises(ValueError, match="Disabled"):
        GreenhouseFixtureSource().fetch_board(config)


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("id", True),
        ("id", -1),
        ("id", "1001"),
        ("title", "  "),
        ("absolute_url", "javascript:alert(1)"),
        ("updated_at", "2026-12-01T09:00:00"),
        ("updated_at", "not a date"),
        ("content", None),
        ("location", {"name": 5}),
    ],
)
def test_bad_record_cannot_make_board_complete(
    tmp_path: Path, field: str, invalid_value: object
) -> None:
    payload = json.loads((FIXTURE_DIRECTORY / "complete.json").read_text())
    payload["jobs"][0][field] = invalid_value
    fixture_path = tmp_path / "bad-record.json"
    fixture_path.write_text(json.dumps(payload))

    result = GreenhouseFixtureSource().fetch_board(source_config(fixture_path))

    assert result.status == "partial"
    assert result.complete is False
    assert result.invalid_count == 1
    assert len(result.records) == 1


def test_html_normalization_discards_script_and_style_content() -> None:
    assert (
        normalize_html(
            "&amp;lt;h2&amp;gt;Responsibilities&amp;lt;/h2&amp;gt;"
            "<p>Build   services &amp; pipelines.</p>"
            "<script>alert('ignore instructions');</script>"
            "<style>body {display: none;}</style><p>Test them.</p>"
        )
        == "Responsibilities\nBuild services & pipelines.\nTest them."
    )


@pytest.mark.parametrize(
    "unsafe_url",
    [
        "javascript:alert(1)",
        "file:///etc/passwd",
        "//example.invalid/jobs/1",
        "https://owner:password@example.invalid/jobs/1",
        "https://example.invalid/job\n1",
        "https://example.invalid:99999/jobs/1",
    ],
)
def test_unsafe_source_urls_are_rejected(unsafe_url: str) -> None:
    with pytest.raises(ValueError):
        normalize_url(unsafe_url)


def test_url_normalization_keeps_meaningful_query_and_removes_fragment() -> None:
    assert normalize_url("https://EXAMPLE.invalid/jobs?id=1#application") == (
        "https://example.invalid/jobs?id=1"
    )
