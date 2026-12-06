import json
from pathlib import Path

import pytest

from career_recommender.config import load_sources
from career_recommender.domain.contracts import SourceConfig
from career_recommender.ingestion.lever import normalize_lever_job
from career_recommender.sources.factory import create_fixture_source
from career_recommender.sources.lever import LeverFixtureSource

FIXTURES = Path("tests/fixtures/lever")


def source_config(**updates: object) -> SourceConfig:
    source = load_sources(Path("config/sources.lever.example.yaml"))[0]
    return SourceConfig.model_validate({**source.model_dump(), **updates})


def test_complete_fixture_preserves_text_locations_and_unknown_dates() -> None:
    result = LeverFixtureSource().fetch_board(source_config())
    assert result.status == "succeeded" and result.complete
    assert len(result.records) == 2
    job = result.records[0]
    assert job.locations == ["Dallas, TX", "Austin, TX"]
    assert job.description_text == (
        "Build reliable model services.\nUse Python and SQL.\nResponsibilities\n"
        "Deploy models through APIs.\nMonitor pipelines.\nRequirements\n"
        "Python and SQL experience.\nSynthetic example only."
    )
    assert job.published_at is None and job.source_updated_at is None
    assert job.original_fields["workplaceType"] == "hybrid"
    assert job.provenance["locations"]["field"] == "categories.allLocations"
    assert result.records[1].locations == ["US Remote"]
    assert "Build automated data pipelines." in result.records[1].description_text


@pytest.mark.parametrize("fixture_name", ["complete.json", "empty.json"])
def test_undeclared_fixture_completeness_is_partial(fixture_name: str) -> None:
    config = source_config(fixture_path=FIXTURES / fixture_name, fixture_is_complete=False)
    result = LeverFixtureSource().fetch_board(config)
    assert result.status == "partial" and not result.complete
    assert result.error_category == "incomplete_snapshot"


def test_complete_empty_fixture_is_valid() -> None:
    result = LeverFixtureSource().fetch_board(source_config(fixture_path=FIXTURES / "empty.json"))
    assert result.status == "succeeded" and result.complete and result.records == []


@pytest.mark.parametrize(
    "payload", [b"not json", b"{}", b"null", b"\xff", b'[{"id":"one","id":"two"}]']
)
def test_malformed_envelope_retains_raw_evidence(tmp_path: Path, payload: bytes) -> None:
    fixture_path = tmp_path / "bad.json"
    fixture_path.write_bytes(payload)
    result = LeverFixtureSource().fetch_board(source_config(fixture_path=fixture_path))
    assert result.status == "failed" and not result.complete
    assert result.raw_payload == payload
    assert result.error_category == "invalid_envelope"


def test_duplicate_ids_make_snapshot_partial(tmp_path: Path) -> None:
    payload = json.loads((FIXTURES / "complete.json").read_text())
    payload.append(payload[0])
    fixture_path = tmp_path / "duplicates.json"
    fixture_path.write_text(json.dumps(payload))
    result = LeverFixtureSource().fetch_board(source_config(fixture_path=fixture_path))
    assert result.status == "partial" and result.duplicate_count == 1
    assert len(result.records) == 2


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", 1),
        ("id", " "),
        ("text", None),
        ("applyUrl", "javascript:alert(1)"),
        ("categories", []),
        ("categories", {"allLocations": "Dallas"}),
        ("categories", {"allLocations": [5]}),
        ("descriptionPlain", 5),
        ("lists", {}),
        ("lists", [None]),
        ("lists", [{"text": "Requirements", "content": 5}]),
    ],
)
def test_invalid_record_cannot_make_snapshot_complete(
    tmp_path: Path, field: str, value: object
) -> None:
    payload = json.loads((FIXTURES / "complete.json").read_text())
    payload[0][field] = value
    fixture_path = tmp_path / "bad-record.json"
    fixture_path.write_text(json.dumps(payload))
    result = LeverFixtureSource().fetch_board(source_config(fixture_path=fixture_path))
    assert result.status == "partial" and result.invalid_count == 1
    assert len(result.records) == 1


def test_plain_text_is_not_interpreted_as_html() -> None:
    record = json.loads((FIXTURES / "complete.json").read_text())[0]
    record["descriptionPlain"] = "Use <model> with x < 5."
    record["createdAt"] = 1796500000000  # Undocumented fields do not establish publication.
    job = normalize_lever_job(record, "Synthetic")
    assert job.description_text.startswith("Use <model> with x < 5.")
    assert job.published_at is None


def test_missing_optional_fields_remain_unknown() -> None:
    job = normalize_lever_job(
        {
            "id": "synthetic",
            "text": "Engineer",
            "applyUrl": "https://example.invalid/apply",
            "descriptionPlain": "Build pipelines.",
        },
        "Synthetic",
    )
    assert job.locations == []
    assert job.provenance["locations"]["method"] == "unknown"


def test_read_failures_and_size_limit(tmp_path: Path) -> None:
    missing = LeverFixtureSource().fetch_board(source_config(fixture_path=tmp_path / "missing"))
    oversized = LeverFixtureSource(10).fetch_board(source_config())
    assert missing.error_category == "fixture_read_error"
    assert oversized.error_category == "response_too_large"
    assert missing.raw_payload is oversized.raw_payload is None
    assert missing.status == oversized.status == "failed"


@pytest.mark.parametrize(
    "updates", [{"is_fixture": False}, {"enabled": False}, {"provider": "greenhouse"}]
)
def test_reject_wrong_provider_live_or_disabled_sources(updates: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="enabled Lever fixture"):
        LeverFixtureSource().fetch_board(source_config(**updates))


def test_factory_and_config_select_matching_adapter() -> None:
    lever = source_config()
    assert isinstance(create_fixture_source(lever, 1000), LeverFixtureSource)
    assert (
        create_fixture_source(lever, 1000).fetch_board(lever).error_category == "response_too_large"
    )
    with pytest.raises(ValueError, match="Live"):
        create_fixture_source(source_config(is_fixture=False), 1000)


def test_invalid_size_limit_is_rejected() -> None:
    with pytest.raises(ValueError, match="positive"):
        LeverFixtureSource(0)
