"""Ingest one board at a time with durable audit records and safe reconciliation."""

import hashlib
import json
import logging
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import Engine, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from career_recommender.domain.contracts import FetchResult, JobSource, SourceConfig, SourceJob
from career_recommender.storage.models import Job, JobVersion, Source, SourceRun
from career_recommender.storage.models import JobSource as JobSourceRow
from career_recommender.storage.objects import ObjectStore

logger = logging.getLogger(__name__)


class IngestionSummary(BaseModel):
    run_id: UUID
    status: str
    complete: bool
    counts: dict[str, int]
    duration_seconds: float
    error_category: str | None = None


def _update_job(job: Job, record: SourceJob, seen_at: datetime) -> None:
    job.title = record.title
    job.company = record.company
    job.apply_url = record.apply_url
    job.locations = record.locations
    job.description_text = record.description_text
    job.published_at = record.published_at
    job.source_updated_at = record.source_updated_at
    job.content_hash = record.content_hash
    job.last_seen_at = seen_at
    job.status = "active"


def _reconcile(
    session: Session,
    source_id: UUID,
    result: FetchResult,
    raw_object_uri: str,
    closure_after_complete_misses: int,
) -> dict[str, int]:
    counts = {
        "seen": len(result.records),
        "new": 0,
        "changed": 0,
        "unchanged": 0,
        "closed": 0,
        "reopened": 0,
        "invalid": result.invalid_count,
        "duplicates": result.duplicate_count,
    }
    source_jobs = {
        source_job.external_job_id: source_job
        for source_job in session.scalars(
            select(JobSourceRow).where(JobSourceRow.source_id == source_id)
        )
    }
    seen_ids = set()
    for record in result.records:
        seen_ids.add(record.external_job_id)
        source_job = source_jobs.get(record.external_job_id)
        if source_job is None:
            job = Job(id=uuid4(), first_seen_at=result.fetched_at)
            _update_job(job, record, result.fetched_at)
            session.add(job)
            session.flush()
            source_job = JobSourceRow(
                id=uuid4(),
                source_id=source_id,
                external_job_id=record.external_job_id,
                job_id=job.id,
                first_seen_at=result.fetched_at,
                last_seen_at=result.fetched_at,
                missing_snapshots=0,
                status="active",
            )
            session.add(source_job)
            counts["new"] += 1
        else:
            job = session.get_one(Job, source_job.job_id)
            counts["changed" if job.content_hash != record.content_hash else "unchanged"] += 1
            counts["reopened"] += int(source_job.status == "closed")
            _update_job(job, record, result.fetched_at)
            source_job.last_seen_at = result.fetched_at
            source_job.missing_snapshots = 0
            source_job.status = "active"

        existing_version = session.scalar(
            select(JobVersion.id).where(
                JobVersion.job_id == job.id, JobVersion.content_hash == record.content_hash
            )
        )
        if existing_version is None:
            session.add(
                JobVersion(
                    id=uuid4(),
                    job_id=job.id,
                    content_hash=record.content_hash,
                    content=record.model_dump(mode="json", exclude={"original_fields"}),
                    raw_object_uri=raw_object_uri,
                    created_at=result.fetched_at,
                )
            )

    # A partial board is useful for updates, but cannot prove that a job is gone.
    if result.status == "succeeded" and result.complete:
        for external_job_id, source_job in source_jobs.items():
            if external_job_id in seen_ids or source_job.status == "closed":
                continue
            source_job.missing_snapshots += 1
            if source_job.missing_snapshots < closure_after_complete_misses:
                continue
            source_job.status = "closed"
            session.flush()
            remaining_active_source = session.scalar(
                select(JobSourceRow.id)
                .where(JobSourceRow.job_id == source_job.job_id, JobSourceRow.status == "active")
                .limit(1)
            )
            if remaining_active_source is None:
                session.get_one(Job, source_job.job_id).status = "closed"
                counts["closed"] += 1
    return counts


def ingest_board(
    engine: Engine,
    object_store: ObjectStore,
    source_config: SourceConfig,
    job_source: JobSource,
    *,
    closure_after_complete_misses: int = 2,
) -> IngestionSummary:
    """Serialize each board, commit a started run, then atomically apply its snapshot."""
    if closure_after_complete_misses < 2:
        raise ValueError("Closure requires at least two complete successful misses")
    if not source_config.is_fixture or not source_config.enabled:
        raise ValueError("Only enabled fixture sources are supported in this slice")
    started = monotonic()
    run_id = uuid4()
    lock_key = int.from_bytes(
        hashlib.sha256(f"{source_config.provider}:{source_config.board_id}".encode()).digest()[:8],
        signed=True,
    )
    # A dedicated connection keeps this session advisory lock across transactions.
    with engine.connect() as connection:
        acquired = connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": lock_key})
        connection.commit()
        if not acquired:
            raise RuntimeError("Another ingestion run is already processing this board")
        try:
            with Session(connection, expire_on_commit=False) as session:
                with session.begin():
                    session.execute(
                        insert(Source)
                        .values(
                            id=uuid4(),
                            provider=source_config.provider,
                            board_id=source_config.board_id,
                            employer=source_config.employer,
                            config_version=source_config.config_version,
                            is_fixture=source_config.is_fixture,
                        )
                        .on_conflict_do_nothing(index_elements=["provider", "board_id"])
                    )
                    source = session.scalars(
                        select(Source).where(
                            Source.provider == source_config.provider,
                            Source.board_id == source_config.board_id,
                        )
                    ).one()
                    if source.is_fixture != source_config.is_fixture:
                        raise ValueError("Fixture and live source identities must remain separate")
                    source.employer = source_config.employer
                    source.config_version = source_config.config_version
                    source_id = source.id
                    session.add(
                        SourceRun(
                            id=run_id,
                            source_id=source_id,
                            config_version=source_config.config_version,
                            status="started",
                            complete=False,
                            started_at=datetime.now(UTC),
                            counts={},
                        )
                    )

                raw_object_uri = None
                manifest_uri = None
                try:
                    result = job_source.fetch_board(source_config)
                    if result.raw_payload is not None:
                        raw_object_uri = object_store.put_raw(result.raw_payload)
                    with session.begin():
                        counts = {
                            "seen": 0,
                            "new": 0,
                            "changed": 0,
                            "unchanged": 0,
                            "closed": 0,
                            "reopened": 0,
                            "invalid": result.invalid_count,
                            "duplicates": result.duplicate_count,
                        }
                        if result.status != "failed":
                            if raw_object_uri is None:
                                raise ValueError(
                                    "Successful fetches require an auditable raw payload"
                                )
                            counts = _reconcile(
                                session,
                                source_id,
                                result,
                                raw_object_uri,
                                closure_after_complete_misses,
                            )
                        summary = IngestionSummary(
                            run_id=run_id,
                            status=result.status,
                            complete=result.complete,
                            counts=counts,
                            duration_seconds=round(monotonic() - started, 6),
                            error_category=result.error_category,
                        )
                        manifest_uri = object_store.put_manifest(
                            run_id,
                            {
                                "schema_version": 1,
                                "provider": source_config.provider,
                                "board_id": source_config.board_id,
                                "is_fixture": source_config.is_fixture,
                                "fixture_is_complete": source_config.fixture_is_complete,
                                "source_config_version": source_config.config_version,
                                "fetched_at": result.fetched_at.isoformat(),
                                "raw_object_uri": raw_object_uri,
                                "checksum_sha256": hashlib.sha256(result.raw_payload).hexdigest()
                                if result.raw_payload is not None
                                else None,
                                "run_id": str(run_id),
                                "fetch_status": result.status,
                                "complete": result.complete,
                                "planned_counts": counts,
                                "run_status_authority": "PostgreSQL source_runs",
                            },
                        )
                        run = session.get_one(SourceRun, run_id)
                        run.status, run.complete = result.status, result.complete
                        run.raw_object_uri, run.manifest_uri = raw_object_uri, manifest_uri
                        run.counts, run.error_category = counts, result.error_category
                        run.finished_at = datetime.now(UTC)
                except Exception:
                    # No payloads or exception messages: either may contain private data.
                    session.rollback()
                    summary = IngestionSummary(
                        run_id=run_id,
                        status="failed",
                        complete=False,
                        counts={},
                        duration_seconds=round(monotonic() - started, 6),
                        error_category="ingestion_error",
                    )
                    with session.begin():
                        run = session.get_one(SourceRun, run_id)
                        run.status, run.complete = "failed", False
                        run.error_category, run.finished_at = (
                            summary.error_category,
                            datetime.now(UTC),
                        )
                        run.raw_object_uri = raw_object_uri
                        run.manifest_uri = manifest_uri
                logger.info(
                    json.dumps(
                        {
                            "event": "source_run_finished",
                            "stage": "ingestion",
                            "provider": source_config.provider,
                            "board_id": source_config.board_id,
                            **summary.model_dump(mode="json"),
                        }
                    )
                )
                return summary
        finally:
            connection.rollback()
            connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": lock_key})
            connection.commit()
