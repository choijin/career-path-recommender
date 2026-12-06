import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from career_recommender.cli import main
from career_recommender.config import (
    PipelineConfig,
    Settings,
    load_pipeline_config,
    load_sources,
)
from career_recommender.domain.contracts import FetchResult, SourceJob


def test_default_configuration_is_offline() -> None:
    sources = load_sources(Path("config/sources.example.yaml"))
    assert len(sources) == 1
    assert all(source.is_fixture and source.fixture_path.is_file() for source in sources)
    assert load_pipeline_config(Path("config/pipeline.yaml")).closure_after_complete_misses == 2


def test_environment_is_validated_without_disclosing_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://example:private@localhost/example")
    assert "private" not in repr(Settings.from_environment())
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(ValidationError):
        Settings.from_environment()


@pytest.mark.parametrize(
    "database_url", ["sqlite:///local.db", "postgresql+asyncpg://localhost/db"]
)
def test_only_supported_database_driver_is_accepted(database_url: str) -> None:
    with pytest.raises(ValidationError):
        Settings(database_url=database_url)


def test_closure_cannot_be_configured_below_two_snapshots() -> None:
    with pytest.raises(ValidationError):
        PipelineConfig(closure_after_complete_misses=1)


def test_live_or_duplicate_sources_are_rejected(tmp_path: Path) -> None:
    example = Path("config/sources.example.yaml").read_text()
    live_config = tmp_path / "sources.yaml"
    live_config.write_text(example.replace("is_fixture: true", "is_fixture: false"))
    with pytest.raises(ValueError, match="Live sources"):
        load_sources(live_config)
    source = load_sources(Path("config/sources.example.yaml"))[0].model_dump(mode="json")
    live_config.write_text(json.dumps({"schema_version": 1, "sources": [source, source]}))
    with pytest.raises(ValueError, match="unique"):
        load_sources(live_config)


def test_hash_ignores_update_timestamp_but_detects_content_changes() -> None:
    job = SourceJob(
        external_job_id="1",
        title="Engineer",
        company="Synthetic",
        apply_url="https://example.invalid/1",
        description_text="Build pipelines",
    )
    updated = SourceJob(**{**job.model_dump(), "source_updated_at": "2026-12-05T12:00:00Z"})
    assert job.content_hash == updated.content_hash
    assert (
        job.content_hash
        != job.model_copy(update={"description_text": "Deploy models"}).content_hash
    )


def test_check_config_does_not_require_database(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["career-recommender", "check-config"])
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://example:private@localhost:1/example")
    assert main() == 0
    output = capsys.readouterr().out
    assert json.loads(output)["live_sources_enabled"] is False
    assert "private" not in output


def test_invalid_configuration_hides_credentials() -> None:
    with pytest.raises(ValidationError) as error:
        Settings(database_url="sqlite://candidate:synthetic-secret@localhost/db")
    assert "synthetic-secret" not in str(error.value)


@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"complete": False},
        {"invalid_count": 1},
        {"duplicate_count": 1},
        {"raw_payload": None},
        {"status": "partial"},
    ],
)
def test_inconsistent_snapshot_cannot_claim_complete_success(
    invalid_fields: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        FetchResult.model_validate(
            {
                "records": [],
                "raw_payload": b"{}",
                "fetched_at": "2026-12-05T12:00:00Z",
                "status": "succeeded",
                "complete": True,
                **invalid_fields,
            }
        )


def test_fetch_contract_rejects_duplicate_normalized_source_keys() -> None:
    job = SourceJob(
        external_job_id="1",
        title="Engineer",
        company="Synthetic",
        apply_url="https://example.invalid/1",
        description_text="Build pipelines",
    )
    with pytest.raises(ValidationError, match="unique"):
        FetchResult(
            records=[job, job],
            raw_payload=b"{}",
            fetched_at="2026-12-05T12:00:00Z",
            status="succeeded",
            complete=True,
        )
