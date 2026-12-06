"""Exercise fixture ingestion against migrated PostgreSQL, never live sources."""

import gzip
import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from career_recommender.domain.contracts import FetchResult, SourceConfig
from career_recommender.ingestion.service import ingest_board
from career_recommender.sources.greenhouse import GreenhouseFixtureSource
from career_recommender.storage.models import Job, JobSource, JobVersion, Source, SourceRun
from career_recommender.storage.objects import LocalObjectStore

pytestmark = pytest.mark.integration

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
FIRST_FETCH_TIME = datetime(2026, 12, 5, 12, tzinfo=UTC)


class FixedSnapshotSource:
    """Control snapshot time without sleeping or changing the machine clock."""

    def __init__(self, result: FetchResult) -> None:
        self.result = result

    def fetch_board(self, source_config: SourceConfig) -> FetchResult:
        return self.result


def fixture_snapshot(
    source_config: SourceConfig,
    *,
    day: int = 0,
    fixture_name: str = "complete.json",
    fixture_path: Path | None = None,
) -> FetchResult:
    snapshot_config = source_config.model_copy(
        update={"fixture_path": fixture_path or source_config.fixture_path.with_name(fixture_name)}
    )
    result = GreenhouseFixtureSource().fetch_board(snapshot_config)
    return result.model_copy(update={"fetched_at": FIRST_FETCH_TIME + timedelta(days=day)})


def job_states(engine: Engine) -> dict[str, dict[str, Any]]:
    with Session(engine) as session:
        records = session.execute(
            select(JobSource, Job).join(Job, Job.id == JobSource.job_id)
        ).all()
        return {
            source_job.external_job_id: {
                "job_id": job.id,
                "first_seen_at": job.first_seen_at,
                "last_seen_at": job.last_seen_at,
                "content_hash": job.content_hash,
                "title": job.title,
                "published_at": job.published_at,
                "source_updated_at": job.source_updated_at,
                "job_status": job.status,
                "source_status": source_job.status,
                "missing_snapshots": source_job.missing_snapshots,
            }
            for source_job, job in records
        }


def uri_path(uri: str) -> Path:
    parsed_uri = urlparse(uri)
    assert parsed_uri.scheme == "file"
    return Path(unquote(parsed_uri.path))


def write_changed_fixture(
    source_config: SourceConfig, destination: Path, *, field: str, value: str
) -> Path:
    payload = json.loads(source_config.fixture_path.read_text())
    payload["jobs"][0][field] = value
    destination.write_text(json.dumps(payload))
    return destination


def test_actual_migration_enables_pgvector_and_matches_models(database_engine: Engine) -> None:
    with database_engine.begin() as connection:
        assert connection.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
        assert connection.scalar(text("SELECT '[1,2,3]'::public.vector::text")) == "[1,2,3]"
        assert connection.scalar(text("SELECT current_schema()")).startswith("test_ingestion_")
        configuration = Config(str(REPOSITORY_ROOT / "alembic.ini"))
        configuration.attributes["connection"] = connection
        command.check(configuration)


def test_replay_preserves_identity_versions_and_reuses_raw_blob(
    database_engine: Engine,
    object_store: LocalObjectStore,
    source_config: SourceConfig,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="career_recommender.ingestion.service")
    first_snapshot = fixture_snapshot(source_config)
    first_run = ingest_board(
        database_engine, object_store, source_config, FixedSnapshotSource(first_snapshot)
    )
    first_states = job_states(database_engine)
    second_snapshot = fixture_snapshot(source_config, day=1)
    second_run = ingest_board(
        database_engine, object_store, source_config, FixedSnapshotSource(second_snapshot)
    )
    second_states = job_states(database_engine)

    assert first_run.status == second_run.status == "succeeded"
    assert first_run.counts["new"] == 2
    assert second_run.counts == {
        "seen": 2,
        "new": 0,
        "changed": 0,
        "unchanged": 2,
        "closed": 0,
        "reopened": 0,
        "invalid": 0,
        "duplicates": 0,
    }
    assert first_states.keys() == second_states.keys()
    for external_id, first_state in first_states.items():
        second_state = second_states[external_id]
        assert second_state["job_id"] == first_state["job_id"]
        assert second_state["first_seen_at"] == first_state["first_seen_at"] == FIRST_FETCH_TIME
        assert second_state["last_seen_at"] == FIRST_FETCH_TIME + timedelta(days=1)
        assert second_state["published_at"] is None

    with Session(database_engine) as session:
        assert session.scalar(select(func.count(Job.id))) == 2
        assert session.scalar(select(func.count(JobSource.id))) == 2
        assert session.scalar(select(func.count(JobVersion.id))) == 2
        runs = list(session.scalars(select(SourceRun).order_by(SourceRun.started_at)))
        assert len(runs) == 2
        assert runs[0].raw_object_uri == runs[1].raw_object_uri
        assert runs[0].manifest_uri != runs[1].manifest_uri
        assert runs[1].counts == second_run.counts
        assert all(run.finished_at is not None and run.complete for run in runs)
        assert runs[0].raw_object_uri is not None
        assert (
            gzip.decompress(uri_path(runs[0].raw_object_uri).read_bytes())
            == first_snapshot.raw_payload
        )
        assert runs[1].manifest_uri is not None
        manifest = json.loads(uri_path(runs[1].manifest_uri).read_text())
        assert manifest["run_id"] == str(second_run.run_id)
        assert manifest["planned_counts"] == second_run.counts
        assert manifest["fetch_status"] == "succeeded"
        assert manifest["run_status_authority"] == "PostgreSQL source_runs"
        assert manifest["schema_version"] == 1
        assert manifest["checksum_sha256"] == hashlib.sha256(first_snapshot.raw_payload).hexdigest()
        assert manifest["is_fixture"] is True
    assert len(list(object_store.root.glob("blobs/sha256/*/*.json.gz"))) == 1
    assert len(list(object_store.root.glob("manifests/*.json"))) == 2
    logged_runs = [
        json.loads(record.message)
        for record in caplog.records
        if record.name == "career_recommender.ingestion.service"
    ]
    assert [record["run_id"] for record in logged_runs] == [
        str(first_run.run_id),
        str(second_run.run_id),
    ]
    assert logged_runs[1]["counts"] == second_run.counts
    assert "Build and deploy Python" not in caplog.text


def test_changed_content_adds_one_immutable_version(
    database_engine: Engine,
    object_store: LocalObjectStore,
    source_config: SourceConfig,
    tmp_path: Path,
) -> None:
    ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config)),
    )
    original_states = job_states(database_engine)
    changed_path = write_changed_fixture(
        source_config,
        tmp_path / "changed.json",
        field="title",
        value="Machine Learning Engineer II",
    )
    changed_run = ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config, day=1, fixture_path=changed_path)),
    )
    changed_states = job_states(database_engine)
    assert changed_run.counts["changed"] == 1
    assert changed_run.counts["unchanged"] == 1
    assert changed_states["1001"]["job_id"] == original_states["1001"]["job_id"]
    assert changed_states["1001"]["first_seen_at"] == FIRST_FETCH_TIME
    assert changed_states["1001"]["content_hash"] != original_states["1001"]["content_hash"]
    with Session(database_engine) as session:
        assert session.scalar(select(func.count(JobVersion.id))) == 3
        original_version = session.scalars(
            select(JobVersion).where(
                JobVersion.job_id == original_states["1001"]["job_id"],
                JobVersion.content_hash == original_states["1001"]["content_hash"],
            )
        ).one()
        assert original_version.content["title"] == "Data Scientist II"


def test_two_complete_misses_close_and_a_later_snapshot_reactivates_jobs(
    database_engine: Engine,
    object_store: LocalObjectStore,
    source_config: SourceConfig,
) -> None:
    ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config)),
    )
    original_states = job_states(database_engine)
    first_miss = ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config, day=1, fixture_name="empty.json")),
    )
    assert first_miss.counts["closed"] == 0
    assert all(
        state["missing_snapshots"] == 1 and state["job_status"] == "active"
        for state in job_states(database_engine).values()
    )
    second_miss = ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config, day=2, fixture_name="empty.json")),
    )
    assert second_miss.counts["closed"] == 2
    assert all(
        state["missing_snapshots"] == 2
        and state["job_status"] == state["source_status"] == "closed"
        for state in job_states(database_engine).values()
    )
    reopened_run = ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config, day=3)),
    )
    assert reopened_run.counts["reopened"] == 2
    for external_id, state in job_states(database_engine).items():
        assert state["job_id"] == original_states[external_id]["job_id"]
        assert state["first_seen_at"] == FIRST_FETCH_TIME
        assert state["missing_snapshots"] == 0
        assert state["job_status"] == state["source_status"] == "active"
    with Session(database_engine) as session:
        assert session.scalar(select(func.count(JobVersion.id))) == 2


@pytest.mark.parametrize("previous_misses", [0, 1])
@pytest.mark.parametrize("fetch_status", ["failed", "partial"])
def test_failed_or_partial_fetch_never_closes_or_advances_missing_count(
    database_engine: Engine,
    object_store: LocalObjectStore,
    source_config: SourceConfig,
    previous_misses: int,
    fetch_status: str,
) -> None:
    ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config)),
    )
    if previous_misses:
        ingest_board(
            database_engine,
            object_store,
            source_config,
            FixedSnapshotSource(fixture_snapshot(source_config, day=1, fixture_name="empty.json")),
        )
    if fetch_status == "failed":
        result = FetchResult(
            status="failed",
            complete=False,
            fetched_at=FIRST_FETCH_TIME + timedelta(days=2),
            error_category="fixture_read_error",
        )
    else:
        result = fixture_snapshot(source_config, day=2, fixture_name="partial.json")
    summary = ingest_board(
        database_engine, object_store, source_config, FixedSnapshotSource(result)
    )
    assert summary.status == fetch_status
    assert not summary.complete
    assert summary.counts["closed"] == 0
    assert all(
        state["missing_snapshots"] == previous_misses and state["job_status"] == "active"
        for state in job_states(database_engine).values()
    )
    with Session(database_engine) as session:
        assert session.get_one(SourceRun, summary.run_id).status == fetch_status


def test_malformed_records_are_audited_without_closing_existing_jobs(
    database_engine: Engine,
    object_store: LocalObjectStore,
    source_config: SourceConfig,
) -> None:
    ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config)),
    )
    ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config, day=1, fixture_name="empty.json")),
    )
    malformed_run = ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config, day=2, fixture_name="malformed.json")),
    )
    assert malformed_run.status == "partial"
    assert malformed_run.error_category == "invalid_records"
    assert malformed_run.counts["invalid"] == 1
    assert malformed_run.counts["closed"] == 0
    assert all(
        state["missing_snapshots"] == 1 and state["job_status"] == "active"
        for state in job_states(database_engine).values()
    )
    with Session(database_engine) as session:
        assert session.get_one(SourceRun, malformed_run.run_id).raw_object_uri is not None


def test_identical_titles_keep_distinct_external_ids(
    database_engine: Engine,
    object_store: LocalObjectStore,
    source_config: SourceConfig,
) -> None:
    ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config)),
    )
    states = job_states(database_engine)
    assert set(states) == {"1001", "1002"}
    assert states["1001"]["title"] == states["1002"]["title"]
    assert states["1001"]["job_id"] != states["1002"]["job_id"]


def test_updated_timestamp_alone_does_not_create_a_content_version(
    database_engine: Engine,
    object_store: LocalObjectStore,
    source_config: SourceConfig,
    tmp_path: Path,
) -> None:
    ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config)),
    )
    changed_path = write_changed_fixture(
        source_config, tmp_path / "updated.json", field="updated_at", value="2026-12-04T18:00:00Z"
    )
    summary = ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config, day=1, fixture_path=changed_path)),
    )
    assert summary.counts["changed"] == 0
    assert summary.counts["unchanged"] == 2
    assert job_states(database_engine)["1001"]["source_updated_at"] == datetime(
        2026, 12, 4, 18, tzinfo=UTC
    )
    assert job_states(database_engine)["1001"]["published_at"] is None
    with Session(database_engine) as session:
        assert session.scalar(select(func.count(JobVersion.id))) == 2


@pytest.mark.parametrize("failure_stage", ["raw", "manifest"])
def test_storage_failure_rolls_back_job_changes_and_marks_started_run_failed(
    database_engine: Engine,
    object_store: LocalObjectStore,
    source_config: SourceConfig,
    tmp_path: Path,
    failure_stage: str,
) -> None:
    class FailingObjectStore(LocalObjectStore):
        def put_raw(self, payload: bytes) -> str:
            if failure_stage == "raw":
                raise OSError("Synthetic storage outage")
            return super().put_raw(payload)

        def put_manifest(self, run_id: UUID, manifest: dict[str, Any]) -> str:
            if failure_stage == "manifest":
                raise OSError("Synthetic storage outage")
            return super().put_manifest(run_id, manifest)

    ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config)),
    )
    original_states = job_states(database_engine)
    changed_path = write_changed_fixture(
        source_config, tmp_path / "retry.json", field="title", value="Machine Learning Engineer II"
    )
    failed_run = ingest_board(
        database_engine,
        FailingObjectStore(object_store.root),
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config, day=1, fixture_path=changed_path)),
    )
    assert failed_run.status == "failed"
    assert failed_run.error_category == "ingestion_error"
    assert job_states(database_engine) == original_states
    with Session(database_engine) as session:
        assert session.scalar(select(func.count(JobVersion.id))) == 2
        assert session.scalar(select(func.count(SourceRun.id))) == 2
        persisted_run = session.get_one(SourceRun, failed_run.run_id)
        assert persisted_run.status == "failed"
        assert persisted_run.finished_at is not None
        assert persisted_run.manifest_uri is None
        assert persisted_run.counts == {}
    retry_run = ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config, day=2, fixture_path=changed_path)),
    )
    assert retry_run.status == "succeeded"
    assert retry_run.counts["changed"] == 1
    with Session(database_engine) as session:
        assert session.scalar(select(func.count(JobVersion.id))) == 3


def test_identical_external_ids_from_different_boards_have_separate_source_keys(
    database_engine: Engine,
    object_store: LocalObjectStore,
    source_config: SourceConfig,
) -> None:
    second_board = source_config.model_copy(update={"board_id": "another_synthetic_fixture"})
    ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config)),
    )
    ingest_board(
        database_engine,
        object_store,
        second_board,
        FixedSnapshotSource(fixture_snapshot(second_board)),
    )
    with Session(database_engine) as session:
        assert session.scalar(select(func.count(Source.id))) == 2
        assert session.scalar(select(func.count(JobSource.id))) == 4
        # Cross-source deduplication is deliberately deferred beyond this first slice.
        assert session.scalar(select(func.count(Job.id))) == 4
        assert session.scalar(select(func.count(JobVersion.id))) == 4


def test_source_config_versions_remain_attached_to_their_original_runs(
    database_engine: Engine,
    object_store: LocalObjectStore,
    source_config: SourceConfig,
) -> None:
    first_run = ingest_board(
        database_engine,
        object_store,
        source_config,
        FixedSnapshotSource(fixture_snapshot(source_config)),
    )
    changed_config = source_config.model_copy(update={"config_version": "synthetic-v2"})
    second_run = ingest_board(
        database_engine,
        object_store,
        changed_config,
        FixedSnapshotSource(fixture_snapshot(changed_config, day=1)),
    )
    with Session(database_engine) as session:
        assert session.scalars(select(Source)).one().config_version == "synthetic-v2"
        assert session.get_one(SourceRun, first_run.run_id).config_version == "synthetic-v1"
        assert session.get_one(SourceRun, second_run.run_id).config_version == "synthetic-v2"
